/**
 * Spec-950: «Acomodar» el texto de la miniatura a mano.
 *
 * El diálogo [data-acomodar-dialogo] muestra la foto sin texto y, encima, el texto que dibuja el
 * Core (transparente): lo que se ve es lo que se guarda. Se arrastra (o se mueve con las flechas),
 * se agranda, se eligen los renglones y la foto. «Guardar» hace PUT …/titles/{diseño}.
 * Las medidas son siempre las del cuadro real (1280 × 720); en pantalla van en porcentaje.
 *
 * UMD: en Node (Vitest) exporta las cuentas; en el navegador se engancha una sola vez.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) module.exports = api;
  else {
    root.ForgeAcomodar = root.ForgeAcomodar || api;
    root.ForgeAcomodar.enganchar(root.document);
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  /** El texto no se sale del cuadro. */
  function adentro(p, medida, cuadro) {
    const eje = (v, largo, tope) => Math.round(Math.min(Math.max(v, 0), Math.max(0, tope - largo)));
    return { x: eje(p.x, medida.w, cuadro[0]), y: eje(p.y, medida.h, cuadro[1]) };
  }

  /** El tamaño de letra más grande con el que el bloque entra en el cuadro. */
  function letraMaxima(px, medida, cuadro, tope) {
    return Math.min(tope, Math.floor(px * Math.min(cuadro[0] / medida.w, cuadro[1] / medida.h) * 0.98));
  }

  /** Cambia de medida sin correrse: el centro queda donde estaba. */
  function centrado(p, antes, ahora) {
    return { x: p.x + (antes.w - ahora.w) / 2, y: p.y + (antes.h - ahora.h) / 2 };
  }

  function enganchar(doc) {
    if (!doc || doc.__forgeAcomodar) return;
    doc.__forgeAcomodar = true;
    let e = null; // lo que se está acomodando
    let pedido = 0;
    let arrastre = null;

    const dialogo = () => doc.querySelector("[data-acomodar-dialogo]");
    const $ = (s) => dialogo().querySelector(s);

    function pintar() {
      const t = $("[data-acomodar-texto]");
      const [W, H] = e.cuadro;
      t.style.left = `${((e.x - e.aire) / W) * 100}%`;
      t.style.top = `${((e.y - e.aire) / H) * 100}%`;
      t.style.width = `${((e.w + 2 * e.aire) / W) * 100}%`;
    }

    function avisar(msg) {
      const el = $("[data-acomodar-error]");
      el.textContent = msg || "";
      el.classList.toggle("hidden", !msg);
    }

    /** Pide el texto con estos renglones y este tamaño; si no entra, lo achica y vuelve a pedir. */
    async function dibujar(inicial) {
      const n = ++pedido;
      const yo = e;
      const url = `${e.api}/titles/${e.design}/text.png?renglones=${e.cortes[e.renglones] || e.lines}&px=${e.px}`;
      let blob;
      try {
        const resp = await fetch(url);
        if (!resp.ok) throw new Error();
        blob = await resp.blob();
      } catch {
        if (yo === e && n === pedido) avisar("No se pudo dibujar el texto. Probá de nuevo.");
        return;
      }
      const img = await createImageBitmap(blob);
      if (yo !== e || n !== pedido) return; // ya se pidió otra cosa
      const ahora = { w: img.width - 2 * e.aire, h: img.height - 2 * e.aire };
      const tope = letraMaxima(e.px, ahora, e.cuadro, e.letra[1]);
      if (tope < e.px) {
        e.px = Math.max(e.letra[0], tope);
        return dibujar(inicial);
      }
      avisar("");
      if (!inicial && e.w) Object.assign(e, centrado(e, e, ahora));
      Object.assign(e, ahora);
      Object.assign(e, adentro(e, e, e.cuadro));
      const t = $("[data-acomodar-texto]");
      if (t.src.startsWith("blob:")) URL.revokeObjectURL(t.src);
      t.src = URL.createObjectURL(blob);
      t.classList.remove("hidden");
      const barra = $("[data-acomodar-letra]");
      barra.max = String(tope);
      barra.value = String(e.px);
      $("[data-acomodar-guardar]").disabled = false;
      pintar();
    }

    function foto(template) {
      e.template = template;
      $("[data-acomodar-foto]").src = $(`[name="acomodar_foto"][value="${template}"]`).dataset.src;
    }

    function abrir(boton) {
      const d = dialogo();
      const t = JSON.parse(boton.dataset.acomodar);
      e = { ...JSON.parse(d.dataset.comun), ...t, renglones: String(t.lines.length), w: 0, h: 0 };
      e.cortes = { ...t.cortes, [e.renglones]: t.lines }; // sus renglones de ahora, tal cual
      avisar("");
      $("[data-acomodar-guardar]").disabled = true;
      $("[data-acomodar-texto]").classList.add("hidden");
      $("[data-acomodar-letra]").min = String(e.letra[0]);
      d.querySelectorAll('[name="acomodar_renglones"]').forEach((r) => {
        r.closest("label").classList.toggle("hidden", !e.cortes[r.value]);
        r.checked = r.value === e.renglones;
      });
      d.querySelectorAll('[name="acomodar_foto"]').forEach((r) => (r.checked = r.value === t.template));
      foto(t.template);
      d.showModal();
      $("[data-acomodar-texto]").focus();
      dibujar(true);
    }

    async function guardar(boton) {
      boton.disabled = true;
      let msg = "No se pudo guardar. Probá de nuevo.";
      try {
        const resp = await fetch(`${e.api}/titles/${e.design}`, {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ template: e.template, lines: e.cortes[e.renglones], px: e.px, x: e.x, y: e.y }),
        });
        if (resp.ok) {
          try { sessionStorage.setItem("forge:miniatura-texto", "1"); } catch { /* sin memoria */ }
          location.reload();
          return;
        }
        const detalle = (await resp.json()).detail;
        if (typeof detalle === "string") msg = detalle;
      } catch { /* sin Core o sin detalle */ }
      boton.disabled = false;
      avisar(msg);
    }

    const mover = (x, y) => {
      Object.assign(e, adentro({ x, y }, e, e.cuadro));
      pintar();
    };

    doc.addEventListener("click", (ev) => {
      if (!dialogo()) return;
      const boton = ev.target.closest("[data-acomodar]");
      if (boton) return abrir(boton);
      if (ev.target.closest("[data-acomodar-cancelar]")) return dialogo().close();
      const g = ev.target.closest("[data-acomodar-guardar]");
      if (g && !g.disabled) guardar(g);
    });

    doc.addEventListener("pointerdown", (ev) => {
      const t = ev.target.closest && ev.target.closest("[data-acomodar-texto]");
      if (!t || !e || ev.button) return;
      ev.preventDefault(); // si no, el navegador arrastra la imagen
      t.focus();
      t.setPointerCapture(ev.pointerId);
      const escala = e.cuadro[0] / $("[data-acomodar-cuadro]").getBoundingClientRect().width;
      arrastre = { id: ev.pointerId, escala, x0: ev.clientX, y0: ev.clientY, x: e.x, y: e.y };
    });
    doc.addEventListener("pointermove", (ev) => {
      if (!arrastre || ev.pointerId !== arrastre.id) return;
      const a = arrastre;
      mover(a.x + (ev.clientX - a.x0) * a.escala, a.y + (ev.clientY - a.y0) * a.escala);
    });
    ["pointerup", "pointercancel"].forEach((n) => doc.addEventListener(n, () => (arrastre = null)));

    doc.addEventListener("keydown", (ev) => {
      if (!e || !ev.target.closest || !ev.target.closest("[data-acomodar-texto]")) return;
      const paso = ev.shiftKey ? 40 : 8;
      const d = { ArrowLeft: [-paso, 0], ArrowRight: [paso, 0], ArrowUp: [0, -paso], ArrowDown: [0, paso] }[ev.key];
      if (!d) return;
      ev.preventDefault();
      mover(e.x + d[0], e.y + d[1]);
    });

    doc.addEventListener("input", (ev) => {
      if (!e || !ev.target.matches("[data-acomodar-letra]")) return;
      // mientras se mueve la barra se estira lo que hay; al soltarla se dibuja de verdad
      const px = Number(ev.target.value);
      const ahora = { w: (e.w * px) / e.px, h: (e.h * px) / e.px };
      Object.assign(e, centrado(e, e, ahora), ahora, { px });
      Object.assign(e, adentro(e, e, e.cuadro));
      pintar();
    });
    doc.addEventListener("change", (ev) => {
      if (!e || !ev.target.closest("[data-acomodar-dialogo]")) return;
      if (ev.target.matches("[data-acomodar-letra]")) dibujar();
      else if (ev.target.name === "acomodar_renglones") { e.renglones = ev.target.value; dibujar(); }
      else if (ev.target.name === "acomodar_foto") foto(ev.target.value);
    });
  }

  return { adentro, letraMaxima, centrado, enganchar };
});
