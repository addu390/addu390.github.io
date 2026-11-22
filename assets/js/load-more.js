// "Show more posts" for a list split over columns. Markup:
//   <button data-load-more="#template-id" data-load-more-batch="6">Show more posts</button>
//   columns marked data-load-more-column; the <template> holds the remaining items,
//   each with its reading position in style="--np-order: N".
// Each click moves the next batch out of the template. Items keep the zig-zag order
// of the two columns above: the lead fills the first data-load-more-lead-rows rows of
// the left column, so card N goes right when N <= rows, else left when N + rows is
// odd (same rule as _layouts/home.html). Card heights differ, so when that column
// already ends more than half a card below the other, the card goes to the shorter
// one instead. On phones the columns merge and CSS orders the cards by --np-order.
(function () {
  'use strict';
  document.querySelectorAll('[data-load-more]').forEach(function (button) {
    var template = document.querySelector(button.getAttribute('data-load-more'));
    if (!template) return;
    var scope = button.closest('.np-frontpage') || document;
    var columns = Array.prototype.slice.call(scope.querySelectorAll('[data-load-more-column]'));
    var items = Array.prototype.slice.call(template.content.children);
    var batch = parseInt(button.getAttribute('data-load-more-batch'), 10) || 6;
    var leadRows = parseInt(button.getAttribute('data-load-more-lead-rows'), 10) || 0;
    // Grid columns stretch to the same height, so compare where their content ends.
    var contentEnd = function (col) {
      var last = col.lastElementChild;
      return last ? last.getBoundingClientRect().bottom : col.getBoundingClientRect().top;
    };
    var columnFor = function (n) {
      if (columns.length < 2) return columns[0];
      var zig = n <= leadRows ? 1 : ((n + leadRows) % 2 === 1 ? 0 : 1);
      var other = 1 - zig;
      var ref = columns[other].lastElementChild || columns[zig].lastElementChild;
      var half = ref ? ref.getBoundingClientRect().height / 2 : 0;
      return contentEnd(columns[zig]) - contentEnd(columns[other]) > half ? columns[other] : columns[zig];
    };
    if (!columns.length || !items.length) { button.hidden = true; return; }

    button.addEventListener('click', function () {
      items.splice(0, batch).forEach(function (item) {
        var order = parseInt(item.style.getPropertyValue('--np-order'), 10) || 0;
        columnFor(order).appendChild(item);
      });
      if (!items.length) button.parentNode.hidden = true;
    });
  });
})();
