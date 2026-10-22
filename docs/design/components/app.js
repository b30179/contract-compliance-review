(function () {
  "use strict";
  const DATA = window.ComplianceData || {};
  const text = (value) => value == null ? "—" : String(value);
  const escapeHtml = (value) => text(value).replace(/[&<>'"]/g, (character) => ({"&":"&amp;","<":"&lt;",">":"&gt;","'":"&#39;","\"":"&quot;"}[character]));
  const contracts = Array.isArray(DATA.contracts) ? DATA.contracts : [];
  const clauses = Array.isArray(DATA.clause_samples) ? DATA.clause_samples : [];

  function currentNavigation() {
    const name = location.pathname.split("/").pop() || "index.html";
    document.querySelectorAll("[data-nav-file]").forEach((link) => {
      const active = link.getAttribute("data-nav-file") === name || (name === "index.html" && link.getAttribute("data-nav-file") === "01-dashboard.html");
      if (active) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    });
  }

  function populateContractSelect(select) {
    if (!select || select.dataset.bound === "true") return;
    select.dataset.bound = "true";
    select.textContent = "";
    contracts.forEach((contract, index) => {
      const option = document.createElement("option");
      option.value = String(index);
      option.textContent = contract.title;
      select.appendChild(option);
    });
  }

  function excerptDescription(contract) {
    const range = `${text(contract.excerpt_start)}–${text(contract.excerpt_end)}`;
    return contract.excerpt_is_partial
      ? `部分摘录｜字符 ${range}；完整合同未加载`
      : `全文资料｜字符 ${range}`;
  }

  function bindContractPreview() {
    document.querySelectorAll("[data-contract-select]").forEach((select) => {
      populateContractSelect(select);
      const target = document.querySelector(select.getAttribute("data-contract-target"));
      const title = document.querySelector(select.getAttribute("data-contract-title"));
      const meta = document.querySelector(select.getAttribute("data-contract-meta"));
      const render = () => {
        const contract = contracts[Number(select.value)] || contracts[0];
        if (!contract) return;
        if (target) target.textContent = contract.text || "—";
        if (title) title.textContent = contract.title || "—";
        if (meta) meta.textContent = `来源资料｜${excerptDescription(contract)}｜弱规则类别：${text(contract.type)}｜原始类型：${text(contract.original_type)}｜${text(contract.source && contract.source.dataset)}`;
      };
      select.addEventListener("change", render);
      render();
    });
  }

  function bindTabs() {
    document.querySelectorAll("[data-tab-group]").forEach((group) => {
      const tabs = group.querySelectorAll("[role=tab]");
      const panels = Array.from(tabs).map((tab) => document.getElementById(tab.getAttribute("aria-controls"))).filter(Boolean);
      const tabList = tabs[0] && tabs[0].parentElement;
      if (tabList) tabList.setAttribute("role", "tablist");
      function activate(tab) {
        const id = tab.getAttribute("aria-controls");
        tabs.forEach((item) => {
          item.setAttribute("aria-selected", String(item === tab));
          item.tabIndex = item === tab ? 0 : -1;
        });
        panels.forEach((panel) => { panel.hidden = panel.id !== id; });
      }
      tabs.forEach((tab, index) => {
        const panel = document.getElementById(tab.getAttribute("aria-controls"));
        tab.id = tab.id || `${tab.getAttribute("aria-controls")}-tab`;
        tab.tabIndex = tab.getAttribute("aria-selected") === "true" ? 0 : -1;
        if (panel) panel.setAttribute("aria-labelledby", tab.id);
        tab.addEventListener("click", () => activate(tab));
        tab.addEventListener("keydown", (event) => {
          let next;
          if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
          else if (event.key === "ArrowLeft") next = (index + tabs.length - 1) % tabs.length;
          else if (event.key === "Home") next = 0;
          else if (event.key === "End") next = tabs.length - 1;
          else return;
          event.preventDefault();
          activate(tabs[next]);
          tabs[next].focus();
        });
      });
    });
  }

  function bindLibrary() {
    const search = document.querySelector("[data-library-search]");
    const type = document.querySelector("[data-library-type]");
    const rows = document.querySelector("[data-library-rows]");
    const detail = document.querySelector("[data-library-detail]");
    if (!rows) return;
    const render = () => {
      const query = (search ? search.value : "").trim().toLowerCase();
      const selectedType = type ? type.value : "all";
      const filtered = contracts.filter((contract) => (selectedType === "all" || contract.type === selectedType) && (`${contract.title} ${contract.contract_id}`.toLowerCase().includes(query)));
      rows.innerHTML = filtered.map((contract) => `<tr><td><span class="table-title">${escapeHtml(contract.title)}</span><span class="table-id">${escapeHtml(contract.contract_id)}</span></td><td>${escapeHtml(contract.type)}</td><td>尚未评估</td><td>${escapeHtml(contract.source && contract.source.dataset)}</td><td><button type="button" data-library-open="${escapeHtml(contract.contract_id)}">查看</button></td></tr>`).join("") || `<tr><td colspan="5">未找到符合当前筛选条件的真实资料摘录。</td></tr>`;
      rows.querySelectorAll("[data-library-open]").forEach((button) => button.addEventListener("click", () => {
        const contract = contracts.find((item) => item.contract_id === button.dataset.libraryOpen);
        if (!contract || !detail) return;
        detail.innerHTML = `<div class="stack-tight"><h3>${escapeHtml(contract.title)}</h3><p class="source-note">${escapeHtml(excerptDescription(contract))}<br>原始类型：${escapeHtml(contract.original_type)}；来源：${escapeHtml(contract.source && contract.source.dataset)}；来源路径：${escapeHtml(contract.source && contract.source.path)}；分片：${escapeHtml(contract.source && contract.source.split)}；许可：${escapeHtml(contract.source && contract.source.license)}</p><pre class="document-scroll">${escapeHtml(contract.text)}</pre></div>`;
      }));
    };
    [search, type].filter(Boolean).forEach((item) => item.addEventListener("input", render));
    render();
  }

  function bindClauseViews() {
    document.querySelectorAll("[data-clause-select]").forEach((select) => {
      const target = document.querySelector(select.getAttribute("data-clause-target"));
      const title = document.querySelector(select.getAttribute("data-clause-title"));
      const partyA = document.querySelector(select.getAttribute("data-party-a"));
      const partyB = document.querySelector(select.getAttribute("data-party-b"));
      const laws = document.querySelector(select.getAttribute("data-clause-laws"));
      if (select.dataset.bound !== "true") {
        select.dataset.bound = "true";
        select.textContent = "";
        clauses.forEach((clause, index) => {
          const option = document.createElement("option");
          option.value = String(index);
          option.textContent = clause.record_id;
          select.appendChild(option);
        });
      }
      const render = () => {
        const clause = clauses[Number(select.value)] || clauses[0];
        if (!clause) return;
        const analysis = clause.annotation && clause.annotation.analysis ? clause.annotation.analysis : {};
        if (target) target.textContent = clause.text || "—";
        if (title) title.textContent = `上游条款标注｜${text(clause.annotation && clause.annotation.label)}`;
        if (partyA) partyA.textContent = text(analysis["甲方"] && analysis["甲方"].reason);
        if (partyB) partyB.textContent = text(analysis["乙方"] && analysis["乙方"].reason);
        if (laws) laws.innerHTML = (clause.law_ref || []).map((law) => `<li>${escapeHtml(law)}</li>`).join("") || "<li>暂无上游法条依据。</li>";
      };
      select.addEventListener("change", render);
      render();
    });
  }

  function bindExpandable() {
    document.querySelectorAll("[data-toggle-target]").forEach((button) => button.addEventListener("click", () => {
      const target = document.querySelector(button.getAttribute("data-toggle-target"));
      if (!target) return;
      const willHide = !target.hidden;
      target.hidden = willHide;
      button.setAttribute("aria-expanded", String(!willHide));
      button.textContent = willHide ? "展开详情" : "收起详情";
    }));
  }

  currentNavigation();
  bindContractPreview();
  bindTabs();
  bindLibrary();
  bindClauseViews();
  bindExpandable();
  window.CompliancePrototype = { data: DATA, escapeHtml };
}());
