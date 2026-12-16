(() => {
  const art = document.querySelector('.reader');
  const shine = art.querySelector('#shine');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let x = 0, y = 0, targetX = 0, targetY = 0;
  let frame = 0, previous = 0, active = false, visible = false;

  function draw() {
    const shift = 96 * x + 44 * y;
    const angle = 13 * y - 6 * x;
    shine.setAttribute('gradientTransform', `translate(${shift} 0) rotate(${angle} 450 194)`);
  }

  function animate(time) {
    frame = 0;
    const blend = 1 - Math.exp(-Math.min(50, time - previous) / 92);
    previous = time;
    x += (targetX - x) * blend;
    y += (targetY - y) * blend;
    if (Math.abs(targetX - x) + Math.abs(targetY - y) < .001) {
      x = targetX;
      y = targetY;
    } else {
      frame = requestAnimationFrame(animate);
    }
    draw();
  }

  function aim(u, v) {
    targetX = Math.max(-1, Math.min(1, u));
    targetY = Math.max(-1, Math.min(1, v));
    if (!frame) frame = requestAnimationFrame(animate);
  }

  function follow(event) {
    if (reduced.matches) return;
    const box = art.getBoundingClientRect();
    active = true;
    aim(2 * (event.clientX - box.left) / box.width - 1,
        2 * (event.clientY - box.top) / box.height - 1);
  }

  function rest() {
    active = false;
    if (reduced.matches) {
      cancelAnimationFrame(frame);
      frame = x = y = 0;
      draw();
      return;
    }
    const box = art.getBoundingClientRect();
    const offset = (box.top + box.height / 2) / innerHeight - .5;
    aim(-offset * .9, offset * 1.25);
  }

  art.addEventListener('pointermove', follow);
  art.addEventListener('pointerdown', follow);
  art.addEventListener('pointerleave', rest);
  art.addEventListener('pointercancel', rest);
  art.addEventListener('pointerup', e => { if (e.pointerType !== 'mouse') rest(); });
  reduced.addEventListener('change', rest);
  new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) rest();
  }).observe(art);
  window.addEventListener('scroll', () => {
    if (visible && !active && !reduced.matches) rest();
  }, { passive: true });
})();
