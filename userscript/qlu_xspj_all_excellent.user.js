// ==UserScript==
// @name         齐鲁工业大学 · 评教助手（优秀/良好各半）
// @namespace    https://jw.qlu.edu.cn
// @version      1.2.0
// @description  在已登录的学生评教页面按优秀/良好各半批量填写，并按评分类型混档以通过校验
// @match        https://jw.qlu.edu.cn/jwglxt/xspjgl/xspj_cxXspjIndex.html*
// @run-at       document-idle
// @grant        none
// ==/UserScript==

/* 直接在评教页按 F12 → Console 粘贴本文件全文回车亦可运行。
 * 修改配置：在控制台先执行 window.QLU_XSPJ_CONFIG = { excellentRatio: 0.5, actionType: 'submit', comment: '' };
 */

/* 齐鲁工业大学评教核心逻辑 —— 供用户脚本与桌面 exe 共用 */
(function () {
  'use strict';

  /* ===================== 配置区 ===================== */
  const CONFIG = Object.assign({
    // 'submit' = 逐门保存并提交；'save' = 只保存不提交
    actionType: 'submit',

    // 优秀占比：0.5 表示优秀、良好各占一半；1 为全优秀，0 为全良好
    excellentRatio: 0.5,

    // 自定义评语；留空则不填写
    comment: '',

    delayBeforeSelectRow: [180, 420],   // 点选左侧课程行前的等待(ms)
    delayAfterFormLoaded: [400, 900],   // 右侧表单加载完成后到开始填表
    delayPerQuestion: [25, 70],         // 每道题之间的等待
    delayBeforeSave: [120, 350],        // 填完到点保存/提交
    delayAfterModalClose: [200, 450],   // 关闭提示框后到下一门
    delayAfterNextPage: [900, 1600],    // 翻页后的等待

    rowLoadTimeout: 10000,              // 单门表单加载超时(ms)
    modalAppearTimeout: 6000,           // 等待保存/提交提示(ms)
  }, window.QLU_XSPJ_CONFIG || {});
  /* ================================================= */

  const PENDING_RE = /未评|未评完|未提交|待评|保存/;
  const $ = window.jQuery;

  let running = false;
  let stopRequested = false;
  let failedIds = {};

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rand = (min, max) => Math.floor(Math.random() * (max - min + 1)) + min;
  const randDelay = ([min, max]) => sleep(rand(min, max));

  // 用完整鼠标事件序列代替 .click()，让依赖 mousedown/mouseup 的页面逻辑也能正常响应
  function simulateClick(el) {
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const opts = {
      bubbles: true,
      cancelable: true,
      view: window,
      clientX: rect.left + rect.width / 2,
      clientY: rect.top + rect.height / 2,
      button: 0,
    };
    el.dispatchEvent(new MouseEvent('mouseover', opts));
    el.dispatchEvent(new MouseEvent('mousedown', opts));
    if (el.focus) el.focus();
    el.dispatchEvent(new MouseEvent('mouseup', opts));
    el.dispatchEvent(new MouseEvent('click', opts));
  }

  function log(msg) {
    const box = document.getElementById('qlu-xspj-log');
    if (box) {
      const line = document.createElement('div');
      line.textContent = '[' + new Date().toLocaleTimeString('zh-CN', { hour12: false }) + '] ' + msg;
      box.appendChild(line);
      box.scrollTop = box.scrollHeight;
    }
    const status = document.getElementById('qlu-xspj-status');
    if (status) status.textContent = msg;
    console.log('[评教全优秀]', msg);
  }

  function createPanel() {
    if (document.getElementById('qlu-xspj-panel')) return;
    const panel = document.createElement('div');
    panel.id = 'qlu-xspj-panel';
    panel.style.cssText =
      'position:fixed;top:16px;right:16px;z-index:999999;width:300px;background:#fff;' +
      'border:1px solid #d0d7de;border-radius:8px;box-shadow:0 6px 24px rgba(0,0,0,.18);' +
      'font:13px/1.5 -apple-system,BlinkMacSystemFont,"Microsoft YaHei",sans-serif;color:#24292f;';
    panel.innerHTML =
      '<div style="padding:10px 12px;border-bottom:1px solid #eaeef2;font-weight:600;">' +
      '评教助手 <span style="font-weight:400;color:#57606a;">(优秀 ' +
      Math.round(CONFIG.excellentRatio * 100) + '% / 良好 ' +
      Math.round((1 - CONFIG.excellentRatio) * 100) + '%，' +
      (CONFIG.actionType === 'submit' ? '保存并提交' : '仅保存') + ')</span></div>' +
      '<div style="padding:8px 12px;display:flex;gap:8px;">' +
      '<button id="qlu-xspj-start" style="padding:4px 14px;cursor:pointer;">开始</button>' +
      '<button id="qlu-xspj-stop" style="padding:4px 14px;cursor:pointer;">停止</button>' +
      '</div>' +
      '<div id="qlu-xspj-status" style="padding:0 12px 8px;color:#57606a;min-height:20px;">准备就绪</div>' +
      '<div id="qlu-xspj-log" style="max-height:180px;overflow:auto;padding:8px 12px;' +
      'border-top:1px solid #eaeef2;background:#f6f8fa;font-size:12px;"></div>';
    document.body.appendChild(panel);

    document.getElementById('qlu-xspj-start').onclick = () => {
      if (running) return;
      running = true;
      stopRequested = false;
      failedIds = {};
      run();
    };
    document.getElementById('qlu-xspj-stop').onclick = () => {
      stopRequested = true;
      log('已请求停止，当前这门处理完后停下');
    };
  }

  // 读取 jqGrid 中尚未提交的行
  function getPendingRows() {
    const rows = [];
    document.querySelectorAll('#tempGrid tbody tr.jqgrow').forEach((tr) => {
      const id = tr.id;
      if (!id || failedIds[id]) return;
      const cell = tr.querySelector('td[aria-describedby="tempGrid_tjztmc"]');
      const status = ((cell && (cell.getAttribute('title') || cell.textContent)) || '').trim();
      if (status && PENDING_RE.test(status)) rows.push({ tr, id, status });
    });
    return rows;
  }

  function cellText(tr, col) {
    const cell = tr.querySelector('td[aria-describedby="tempGrid_' + col + '"]');
    return ((cell && (cell.getAttribute('title') || cell.textContent)) || '').trim();
  }

  // 触发页面自带的 onSelectRow，加载右侧评价表单
  async function selectRow(item) {
    await randDelay(CONFIG.delayBeforeSelectRow);
    const targetJxbId = cellText(item.tr, 'jxb_id');
    const body = document.querySelector('.xspj-body');

    if ($ && $.fn.jqGrid) {
      $('#tempGrid').jqGrid('setSelection', item.id, true);
    } else {
      simulateClick(item.tr);
    }

    let waited = 0;
    while (waited < CONFIG.rowLoadTimeout) {
      const cur = document.querySelector('.xspj-body');
      if (cur && (!targetJxbId || cur.getAttribute('data-jxb_id') === targetJxbId)) {
        return true;
      }
      // jqGrid API 未生效时回退为直接点击行
      if (waited === 1200 && !($ && $.fn.jqGrid)) simulateClick(item.tr);
      await sleep(200);
      waited += 200;
    }
    return false;
  }

  // 按 data-dyf 从高到低排序：index 0 = 优秀(A)，index 1 = 良好(B)
  function sortRadios(radios) {
    return Array.from(radios).sort((a, b) => {
      const sa = parseInt(a.getAttribute('data-dyf'), 10) || 0;
      const sb = parseInt(b.getAttribute('data-dyf'), 10) || 0;
      return sb - sa;
    });
  }

  // 勾选并回读校验，防止自定义 radio 样式吞掉原生点击事件
  function setRadio(target) {
    if (!target || target.disabled) return false;
    simulateClick(target);
    target.checked = true;
    if ($) {
      $(target).prop('checked', true).trigger('change');
    } else {
      target.dispatchEvent(new Event('change', { bubbles: true }));
    }
    return target.checked === true;
  }

  // 按页面的一级指标/评分类型切分题目；无标题行时退化为每 2 题一组
  function getScoreTypeGroups() {
    const body = document.querySelector('.xspj-body') || document;
    const groups = [];
    let currentKey = 'default';

    body.querySelectorAll('tr').forEach((tr) => {
      const radios = tr.querySelectorAll('input.radio-pjf[type="radio"]');
      if (radios.length >= 2) {
        const last = groups[groups.length - 1];
        if (!last || last.key !== currentKey) groups.push({ key: currentKey, rows: [] });
        groups[groups.length - 1].rows.push(tr);
        return;
      }
      const text = (tr.textContent || '').replace(/\s+/g, ' ').trim();
      if (text && text.length < 80 && !tr.querySelector('textarea')) {
        currentKey = (tr.closest('tbody') ? 'tb' : 't') + ':' + text;
      }
    });

    if (groups.length === 1 && groups[0].key === 'default') {
      const rows = groups[0].rows;
      groups.length = 0;
      for (let i = 0; i < rows.length; i += 2) {
        groups.push({ key: 'pair-' + i, rows: rows.slice(i, i + 2) });
      }
    }
    return groups;
  }

  async function fillCurrentForm() {
    await randDelay(CONFIG.delayAfterFormLoaded);
    const groups = getScoreTypeGroups();
    const r = Math.min(1, Math.max(0, CONFIG.excellentRatio));
    let excellentCount = 0;
    let goodCount = 0;
    let total = 0;

    for (const group of groups) {
      const n = group.rows.length;
      // 每组目标优秀题数：按组内比例四舍五入，且至少留 1 题良好以通过“不可全部同一评分项”
      let targetExcellent = Math.round(n * r);
      if (n >= 2 && r < 1) targetExcellent = Math.min(Math.max(targetExcellent, 1), n - 1);
      if (r >= 1) targetExcellent = n;
      if (r <= 0) targetExcellent = 0;

      // 把优秀位置均匀分散到组内（Bresenham 式分配）
      let acc = 0;
      for (let i = 0; i < n; i++) {
        if (stopRequested) return { count: 0, excellentCount: 0, goodCount: 0, groups: 0 };
        acc += targetExcellent;
        const isExcellent = acc >= n;
        if (isExcellent) acc -= n;

        const sorted = sortRadios(group.rows[i].querySelectorAll('input.radio-pjf[type="radio"]'));
        const target = isExcellent ? sorted[0] : (sorted[1] || sorted[0]);
        setRadio(target);
        if (isExcellent) excellentCount++; else goodCount++;
        total++;
        await randDelay(CONFIG.delayPerQuestion);
      }
    }

    if (CONFIG.comment) {
      const ta = document.querySelector('.xspj-body textarea[name="py"]');
      if (ta) {
        ta.value = CONFIG.comment;
        ta.dispatchEvent(new Event('input', { bubbles: true }));
        ta.dispatchEvent(new Event('change', { bubbles: true }));
        ta.dispatchEvent(new Event('blur', { bubbles: true }));
      }
    }
    return { count: total, excellentCount, goodCount, groups: groups.length };
  }

  // 点击保存/提交前接管 confirm/alert，记录提示文本并避免原生模态框阻塞循环
  let lastAlert = '';
  function installDialogHook() {
    if (installDialogHook._installed) return;
    installDialogHook._installed = true;
    window.confirm = () => true;
    window.alert = (msg) => {
      lastAlert = String(msg || '').replace(/\s+/g, ' ').trim();
      log('页面提示：' + lastAlert.slice(0, 140));
    };
  }

  // 读取可见弹窗的文字和关闭按钮，区分成功与校验失败
  function inspectDialog() {
    const jq = document.getElementById('alertmod_tempGrid');
    if (jq && jq.offsetParent !== null) {
      const text = ((jq.querySelector('.ui-jqdialog-content') || jq).textContent || '')
        .replace(/\s+/g, ' ').trim();
      return {
        text,
        close: jq.querySelector('.ui-jqdialog-titlebar-close') || jq.querySelector('#btn_ok'),
      };
    }
    const ok = document.getElementById('btn_ok');
    if (ok && ok.offsetParent !== null) {
      const box = ok.closest('.ui-dialog, .modal, .bootbox') || ok.parentElement;
      const text = ((box ? box.textContent : '') || '')
        .replace(ok.textContent, '').replace(/\s+/g, ' ').trim();
      return { text, close: ok };
    }
    const modal = document.querySelector('.bootbox.modal.in, .modal.in');
    if (modal && modal.offsetParent !== null) {
      const text = ((modal.querySelector('.modal-body') || modal).textContent || '')
        .replace(/\s+/g, ' ').trim();
      return {
        text,
        close: modal.querySelector('.modal-footer .btn-primary') ||
          modal.querySelector('.modal-footer .btn-default'),
      };
    }
    return null;
  }

  const ERROR_RE = /不可|不能|失败|错误|异常|请重新|未通过/;

  async function submitCurrentForm() {
    await randDelay(CONFIG.delayBeforeSave);
    installDialogHook();
    lastAlert = '';
    const selector = CONFIG.actionType === 'submit' ? '#btn_xspj_tj' : '#btn_xspj_bc';
    const btn = document.querySelector(selector);
    if (!btn || btn.offsetParent === null) {
      log('未找到按钮 ' + selector + '，请检查当前表单');
      return false;
    }
    simulateClick(btn);

    let waited = 0;
    while (waited < CONFIG.modalAppearTimeout) {
      if (lastAlert) {
        if (ERROR_RE.test(lastAlert)) {
          log('提交被系统拦截：' + lastAlert.slice(0, 140));
          return false;
        }
        return true;
      }
      const dlg = inspectDialog();
      if (dlg && dlg.text) {
        log('页面提示：' + dlg.text.slice(0, 140));
        if (dlg.close) simulateClick(dlg.close);
        return !ERROR_RE.test(dlg.text);
      }
      await sleep(180);
      waited += 180;
    }
    log('未捕获到保存/提交提示框，请检查列表状态');
    return true;
  }

  async function goToNextPage() {
    const next = document.getElementById('next_pager');
    if (!next || next.classList.contains('ui-state-disabled')) return false;
    log('本页处理完毕，翻到下一页');
    simulateClick(next);
    await randDelay(CONFIG.delayAfterNextPage);
    return true;
  }

  async function run() {
    if (!$) {
      log('页面未检测到 jQuery，请刷新评教页后重试');
      running = false;
      return;
    }
    let processed = 0;

    while (!stopRequested) {
      const pending = getPendingRows();
      if (pending.length === 0) {
        if (await goToNextPage()) continue;
        log('全部处理完成，共处理 ' + processed + ' 门');
        break;
      }

      const item = pending[0];
      const kcmc = cellText(item.tr, 'kcmc');
      const jsxm = cellText(item.tr, 'jzgmc');
      log('[' + (processed + 1) + '] ' + jsxm + ' - ' + kcmc + '（' + item.status + '）');

      const loaded = await selectRow(item);
      if (!loaded) {
        failedIds[item.id] = true;
        log('表单加载超时，跳过：' + kcmc);
        continue;
      }

      const result = await fillCurrentForm();
      if (stopRequested) break;
      if (result.count === 0) {
        failedIds[item.id] = true;
        log('未找到评价题项，跳过：' + kcmc);
        continue;
      }

      log('已填 ' + result.count + ' 题 / ' + result.groups + ' 个评分类型：优秀 ' +
        result.excellentCount + ' / 良好 ' + result.goodCount);
      const ok = await submitCurrentForm();
      if (!ok) {
        stopRequested = true;
        log('已停止，累计处理 ' + processed + ' 门；请查看上方系统拦截原因');
        break;
      }
      processed++;
    }
    running = false;
    if (stopRequested) log('已停止，累计处理 ' + processed + ' 门');
  }

  $(document).ready(() => {
    createPanel();
    log('准备就绪，点击“开始”按优秀/良好各半自动填写');
  });
})();
