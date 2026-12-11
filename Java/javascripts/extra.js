console.log('Java 后端学习手册已加载');

function initMindmap() {
  const app = document.getElementById('mindmap-app');
  if (!app || app.dataset.ready === 'true') return;
  app.dataset.ready = 'true';

  const details = Array.from(app.querySelectorAll('details'));
  const search = document.getElementById('mindmap-search');
  const status = document.getElementById('mindmap-search-status');
  const items = Array.from(app.querySelectorAll('.mindmap-tree li'));

  function labelFor(item) {
    return item.querySelector(':scope > .mindmap-leaf-link .mindmap-label')
      || item.querySelector(':scope > .mindmap-knowledge-link .mindmap-label')
      || item.querySelector(':scope > .mindmap-group-label')
      || item.querySelector(':scope > details > summary .mindmap-label');
  }

  function expandAll() {
    details.forEach((detail) => { detail.open = true; });
  }

  function collapseChapters() {
    details.forEach((detail) => {
      detail.open = detail.hasAttribute('data-default-open');
    });
  }

  function clearSearch() {
    items.forEach((item) => item.classList.remove('mindmap-filtered'));
    app.querySelectorAll('.mindmap-search-hit').forEach((label) => {
      label.classList.remove('mindmap-search-hit');
    });
    status.textContent = '';
  }

  function filterNodes() {
    clearSearch();
    const query = search.value.trim().toLocaleLowerCase();
    if (!query) return;

    const matches = items.filter((item) => {
      const label = labelFor(item);
      return label && label.textContent.toLocaleLowerCase().includes(query);
    });

    if (matches.length === 0) {
      status.textContent = '没有匹配节点';
      return;
    }

    items.forEach((item) => {
      if (!item.textContent.toLocaleLowerCase().includes(query)) {
        item.classList.add('mindmap-filtered');
      }
    });

    matches.forEach((item) => {
      const label = labelFor(item);
      if (label) label.classList.add('mindmap-search-hit');
      let parent = item.parentElement;
      while (parent && parent !== app) {
        if (parent.tagName === 'DETAILS') parent.open = true;
        parent = parent.parentElement;
      }
    });

    details.forEach((detail) => {
      if (detail.textContent.toLocaleLowerCase().includes(query)) detail.open = true;
    });
    status.textContent = `匹配 ${matches.length} 个节点`;
  }

  app.addEventListener('click', (event) => {
    const button = event.target.closest('[data-mindmap-action]');
    if (!button) return;
    const action = button.dataset.mindmapAction;

    if (action === 'chapters') {
      details.forEach((detail) => {
        detail.open = ['root', 'category', 'volume'].includes(detail.dataset.mindmapLevel);
      });
    }
    if (action === 'expand') expandAll();
    if (action === 'collapse') {
      if (search) {
        search.value = '';
        clearSearch();
      }
      collapseChapters();
    }
    if (action === 'print') {
      window.print();
    }
    if (action === 'fullscreen') {
      if (document.fullscreenElement) {
        document.exitFullscreen();
      } else if (app.requestFullscreen) {
        app.requestFullscreen().catch(() => {
          status.textContent = '当前浏览器未允许全屏';
        });
      } else {
        status.textContent = '当前浏览器不支持全屏';
      }
    }
  });

  if (search) {
    let searchTimer;
    search.addEventListener('input', () => {
      window.clearTimeout(searchTimer);
      searchTimer = window.setTimeout(filterNodes, 80);
    });
    search.addEventListener('keydown', (event) => {
      if (event.key === 'Escape') {
        search.value = '';
        clearSearch();
        collapseChapters();
      }
    });
    const initialQuery = new URLSearchParams(window.location.search).get('kq');
    if (initialQuery) {
      search.value = initialQuery;
      filterNodes();
    }
  }
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initMindmap);
} else {
  initMindmap();
}

if (window.document$) {
  window.document$.subscribe(initMindmap);
}
