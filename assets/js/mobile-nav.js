// Phones: the top-bar button opens the page's own sidebar ([data-sidebar]) as a sheet
// under the bar (_sass/_mobile-nav.scss). A link inside closes it (a table of contents
// entry jumps there), as do the button, Escape and widening to desktop.
document.addEventListener('DOMContentLoaded', function () {
  var toggle = document.querySelector('.mobile-sidebar-toggle');
  var sidebar = document.querySelector('[data-sidebar]');
  if (!toggle || !sidebar) return;
  var icon = toggle.querySelector('.np-icon');

  function set(open) {
    document.body.classList.toggle('np-sidebar-open', open);
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    toggle.setAttribute('aria-label', open ? 'Close sidebar' : 'Open sidebar');
    if (icon) {
      icon.classList.toggle('np-icon--sidebar', !open);
      icon.classList.toggle('np-icon--close', open);
    }
  }

  toggle.addEventListener('click', function () {
    set(!document.body.classList.contains('np-sidebar-open'));
  });
  sidebar.addEventListener('click', function (e) {
    if (e.target.closest('a')) set(false);
  });
  document.addEventListener('keydown', function (e) {
    if (e.key === 'Escape') set(false);
  });
  var wide = window.matchMedia('(min-width: 48em)');
  (wide.addEventListener ? wide.addEventListener.bind(wide, 'change') : wide.addListener.bind(wide))(function (e) {
    if (e.matches) set(false);
  });
});
