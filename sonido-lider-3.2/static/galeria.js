// Carrusel horizontal continuo, arrastrable y con profundidad 3D. Sin flechas.
(function () {
  var stage = document.getElementById('galStage');
  var track = document.getElementById('galTrack');
  if (!stage || !track) return;

  var originals = Array.prototype.slice.call(track.querySelectorAll('.gal-tile'));
  if (!originals.length) return;
  var reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  originals.forEach(function (tile, index) {
    tile.dataset.index = String(index);
    var img = tile.querySelector('img');
    if (img.complete) img.classList.add('ok');
    else img.addEventListener('load', function () { img.classList.add('ok'); }, { once: true });
  });

  // Duplicar el conjunto para crear un bucle continuo sin salto visual.
  originals.forEach(function (tile) {
    var clone = tile.cloneNode(true);
    clone.classList.add('gal-clone');
    clone.setAttribute('aria-hidden', 'true');
    clone.removeAttribute('tabindex');
    clone.querySelectorAll('[id]').forEach(function (el) { el.removeAttribute('id'); });
    track.appendChild(clone);
  });

  var offset = 0, half = 0, last = 0, raf = 0;
  var speed = 34; // píxeles por segundo
  var paused = false, dragging = false, startX = 0, startOffset = 0, moved = false;
  function measure() {
    half = track.scrollWidth / 2;
    if (half > 0) offset = ((offset % half) + half) % half;
    render();
  }
  function render() { track.style.transform = 'translate3d(' + (-offset) + 'px,0,0)'; }
  function frame(now) {
    if (!last) last = now;
    var dt = Math.min((now - last) / 1000, 0.05);
    last = now;
    if (!paused && !dragging && !reduce && half > 0) {
      offset = (offset + speed * dt) % half;
      render();
    }
    raf = requestAnimationFrame(frame);
  }
  stage.addEventListener('mouseenter', function () { paused = true; });
  stage.addEventListener('mouseleave', function () { paused = false; });
  stage.addEventListener('focusin', function () { paused = true; });
  stage.addEventListener('focusout', function () { paused = false; });

  stage.addEventListener('pointerdown', function (e) {
    if (e.target.closest('button, a')) return;
    dragging = true; moved = false; paused = true;
    startX = e.clientX; startOffset = offset;
    stage.classList.add('arrastrando');
    if (stage.setPointerCapture) stage.setPointerCapture(e.pointerId);
  });
  stage.addEventListener('pointermove', function (e) {
    if (dragging) {
      var dx = e.clientX - startX;
      if (Math.abs(dx) > 5) moved = true;
      if (half > 0) {
        offset = ((startOffset - dx) % half + half) % half;
        render();
      }
      return;
    }
    var tile = e.target.closest('.gal-tile');
    if (!tile || reduce) return;
    var r = tile.getBoundingClientRect();
    var x = (e.clientX - r.left) / r.width - .5;
    var y = (e.clientY - r.top) / r.height - .5;
    tile.style.setProperty('--ry', (x * 8).toFixed(2) + 'deg');
    tile.style.setProperty('--rx', (-y * 7).toFixed(2) + 'deg');
  });
  function endDrag() {
    if (!dragging) return;
    dragging = false; stage.classList.remove('arrastrando');
    // Mantener pausa breve al soltar y reanudar la marcha continua.
    window.setTimeout(function () { if (!stage.matches(':hover')) paused = false; }, 500);
  }
  stage.addEventListener('pointerup', endDrag);
  stage.addEventListener('pointercancel', endDrag);
  stage.addEventListener('lostpointercapture', endDrag);

  // Evitar que un arrastre abra el visor.
  stage.addEventListener('click', function (e) {
    var tile = e.target.closest('.gal-tile');
    if (!tile) return;
    if (moved) { e.preventDefault(); e.stopPropagation(); moved = false; return; }
    var index = Number(tile.dataset.index);
    if (Number.isFinite(index)) openViewer(index);
  });
  stage.addEventListener('keydown', function (e) {
    var tile = e.target.closest('.gal-tile');
    if (tile && (e.key === 'Enter' || e.key === ' ')) {
      e.preventDefault(); openViewer(Number(tile.dataset.index));
    }
  });

  var dialog = document.getElementById('galVisor');
  var full = document.getElementById('galImg');
  var caption = document.getElementById('galCap');
  var close = document.getElementById('galCerrar');
  var current = 0;
  function details(i) {
    var tile = originals[(i + originals.length) % originals.length];
    return { src: tile.dataset.full, title: tile.dataset.titulo || '', desc: tile.dataset.desc || '' };
  }
  function show(i) {
    current = (i + originals.length) % originals.length;
    var d = details(current), image = new Image();
    full.classList.add('cambia');
    image.onload = function () { full.src = d.src; full.alt = d.title; full.classList.remove('cambia'); };
    image.onerror = function () { full.src = d.src; full.classList.remove('cambia'); };
    image.src = d.src;
    caption.textContent = '';
    var strong = document.createElement('b'); strong.textContent = d.title;
    caption.appendChild(strong);
    caption.appendChild(document.createTextNode(d.desc));
  }
  function openViewer(i) {
    if (!dialog || typeof dialog.showModal !== 'function') return;
    show(i); dialog.showModal(); paused = true;
  }
  if (close) close.addEventListener('click', function () { dialog.close(); });
  if (dialog) {
    dialog.addEventListener('close', function () { if (!stage.matches(':hover')) paused = false; });
    dialog.addEventListener('click', function (e) { if (e.target === dialog) dialog.close(); });
    dialog.addEventListener('keydown', function (e) {
      if (e.key === 'ArrowRight') show(current + 1);
      if (e.key === 'ArrowLeft') show(current - 1);
    });
    var touchX = null;
    dialog.addEventListener('pointerdown', function (e) { touchX = e.clientX; });
    dialog.addEventListener('pointerup', function (e) {
      if (touchX === null) return;
      var dx = e.clientX - touchX; touchX = null;
      if (Math.abs(dx) > 45) show(current + (dx < 0 ? 1 : -1));
    });
  }

  if ('ResizeObserver' in window) new ResizeObserver(measure).observe(track);
  else window.addEventListener('resize', measure);
  measure();
  if (!reduce) raf = requestAnimationFrame(frame);
  window.addEventListener('beforeunload', function () { if (raf) cancelAnimationFrame(raf); });
})();