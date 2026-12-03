// Confirma acciones destructivas. El panel no permite scripts en línea, por eso se usa data-confirm.
document.addEventListener('click', function (e) {
  var el = e.target.closest('[data-confirm]');
  if (el && !window.confirm(el.getAttribute('data-confirm'))) e.preventDefault();
});
