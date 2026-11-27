// Smart Study Planner — small frontend helpers
document.addEventListener('DOMContentLoaded', function () {
  // Auto-dismiss only SUCCESS/INFO flash alerts (errors stay visible!)
  document.querySelectorAll('.alert').forEach(function (el) {
    if (el.classList.contains('alert-danger') || el.classList.contains('alert-warning')) {
      return; // keep errors/warnings on screen so the user can read them
    }
    setTimeout(function () {
      el.style.transition = 'opacity 0.4s';
      el.style.opacity = '0';
      setTimeout(function () { el.remove(); }, 450);
    }, 4500);
  });
});
