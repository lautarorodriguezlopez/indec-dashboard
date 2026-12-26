// Animaciones de RADARG con anime.js (MIT). Es un agregado: el sitio funciona igual sin este módulo.
// - Solo se animan opacidad, transformaciones y trazos SVG: nada que mueva el resto de la página.
// - Si la persona pidió menos movimiento (prefers-reduced-motion), no se anima nada.
// - Sin HTML generado acá: solo se cambian estilos y el texto de los contadores (textContent).
import { animate, stagger } from "animejs";
import { createDrawable } from "animejs/svg";

const raiz = document.documentElement;
const quieto = matchMedia("(prefers-reduced-motion: reduce)");
const VUELTA = 7000; // ms por vuelta del barrido
let barrido = null;
let ecos = [];

function entrar(elementos, opciones = {}) {
  if (!elementos.length) return;
  animate(elementos, {
    opacity: [0, 1],
    y: [opciones.y ?? 14, 0],
    duration: opciones.duracion ?? 520,
    delay: stagger(opciones.paso ?? 45, { start: opciones.inicio ?? 0 }),
    ease: "outCubic",
    // Al terminar se quitan los estilos en línea: el diseño vuelve a depender solo de la hoja de estilos
    onComplete: (a) => a.targets.forEach((el) => { el.style.opacity = ""; el.style.transform = ""; }),
  });
}

function dibujar(trazos, opciones = {}) {
  trazos.forEach((t, i) => {
    try {
      animate(createDrawable(t), {
        draw: ["0 0", "0 1"],
        duration: opciones.duracion ?? 900,
        delay: (opciones.inicio ?? 0) + i * (opciones.paso ?? 60),
        ease: "inOutCubic",
        onComplete: () => { t.removeAttribute("stroke-dasharray"); t.removeAttribute("stroke-dashoffset"); t.removeAttribute("pathLength"); t.style.strokeDasharray = ""; t.style.strokeDashoffset = ""; },
      });
    } catch (e) { /* un trazo raro no frena el resto */ }
  });
}

function contar(el) {
  const fin = Number(el.dataset.valor), unidad = el.dataset.unidad, fmt = window.Tablero?.fmtDest;
  if (!Number.isFinite(fin) || !fmt) return;
  const final = el.textContent, estado = { v: 0 };
  animate(estado, {
    v: fin, duration: 1100, ease: "outExpo",
    onUpdate: () => { el.textContent = fmt(unidad, estado.v); },
    onComplete: () => { el.textContent = final; },
  });
}

function radar() {
  const haz = document.getElementById("radar-barrido");
  if (!haz) return;
  if (barrido) barrido.pause();
  ecos.forEach((a) => a.pause());
  barrido = animate(haz, { rotate: [0, 360], duration: VUELTA, ease: "linear", loop: true });
  // Cada punto "responde" cuando el haz le pasa por encima: el retraso depende de su ángulo
  ecos = [...document.querySelectorAll("#radar .eco")].map((eco) => {
    const halo = eco.querySelector(".halo"), g = Number(eco.dataset.g) || 0;
    animate(eco, { opacity: [0, 1], duration: 400, delay: 300 + (g / 360) * 1200, ease: "outQuad", onComplete: () => { eco.style.opacity = ""; } });
    return animate(halo, {
      r: [5, 16], opacity: [0.55, 0],
      duration: 1500, delay: (g / 360) * VUELTA, loopDelay: VUELTA - 1500, loop: true, ease: "outQuad",
    });
  });
}

function portada() {
  const p = document.getElementById("portada");
  if (!p || p.hidden) return;
  entrar([...p.querySelectorAll(".hero-txt > *, .hero-datos > li")], { paso: 70, y: 16, duracion: 620 });
  const fig = p.querySelector(".radar");
  if (fig) animate(fig, { opacity: [0, 1], scale: [0.92, 1], duration: 800, delay: 150, ease: "outCubic", onComplete: () => { fig.style.opacity = ""; fig.style.transform = ""; } });
  radar();
  entrar([...p.querySelectorAll("#destacados > *")], { inicio: 350, paso: 60 });
  p.querySelectorAll("#destacados .v").forEach(contar);
  dibujar([...p.querySelectorAll("#destacados .spark polyline")], { inicio: 500, paso: 70, duracion: 1000 });
  entrar([...p.querySelectorAll("#semaforo > *")], { inicio: 500, paso: 35 });
  entrar([...p.querySelectorAll(".mapa > *")], { inicio: 600, paso: 35 });
}

function panel(tab) {
  const p = document.getElementById(tab);
  if (!p || p.hidden) return;
  entrar([...p.querySelectorAll(".kpis > *, .fuentes > *")], { paso: 40, y: 10, duracion: 420 });
  // Solo los gráficos que se ven al entrar: el resto ya está dibujado cuando se llega con el dedo
  const alto = window.innerHeight;
  const visibles = [...p.querySelectorAll(".cards > .card, .calc")].filter((c) => { const r = c.getBoundingClientRect(); return r.top < alto && r.bottom > 0; });
  entrar(visibles, { inicio: 120, paso: 60, y: 12 });
  visibles.forEach((c, i) => dibujar([...c.querySelectorAll('svg.chart path[fill="none"][stroke-width="2"]')], { inicio: 220 + i * 60, duracion: 850 }));
}

function manejar(tab) {
  raiz.classList.remove("esperando-anim");
  if (quieto.matches) return;
  if (tab === "portada") portada(); else { if (barrido) barrido.pause(); ecos.forEach((a) => a.pause()); panel(tab); }
}

document.addEventListener("radarg:panel", (ev) => manejar(ev.detail?.tab));
// El barrido no gira con la pestaña del navegador en segundo plano
document.addEventListener("visibilitychange", () => {
  if (!barrido) return;
  const enPortada = !document.getElementById("portada")?.hidden;
  if (document.hidden || !enPortada) { barrido.pause(); ecos.forEach((a) => a.pause()); }
  else { barrido.play(); ecos.forEach((a) => a.play()); }
});

// Si la página ya se dibujó antes de que cargara este módulo, se anima lo que está a la vista
const actual = document.querySelector(".panel:not([hidden])");
if (actual && actual.querySelector(".kpi, .dest, .fuente")) manejar(actual.id);
