/* TlapOS web · Claves SAT, Facturación (exportar para timbrar) y datos del negocio (nombre, IVA, descuento, ticket y logo; los edita solo el root). */
"use strict";
(window.TLAP_MODULOS = window.TLAP_MODULOS || []).push(function (T) {
  const { h, api, aviso, hoja, formulario, confirmar, dinero, num, uuid, E, subtabs, bajarBlob, abrirArchivo, dato } = T;

  // ------------------------------------------------------------------ Claves SAT
  const S = () => (E.sat = E.sat || { alcance: "material", ref: "", clave: "", unidad: "", consulta: "" });
  async function cargarSat() {
    try { S().resumen = await api("GET", "/sat/resumen"); } catch (e) { aviso(e.message, true); }
    if (E.pestana === "sat") T.repintar();
  }
  async function consultarClave(codigo) {
    const s = S();
    s.consulta = codigo.toUpperCase();
    if (s.consulta.length !== 4) { s.consultado = null; T.repintar(); return; }
    try { s.consultado = await api("GET", "/sat/clave/" + encodeURIComponent(s.consulta)); } catch (e) { s.consultado = null; aviso(e.message, true); }
    T.repintar();
  }
  function vistaSat() {
    const s = S(), r = s.resumen;
    const cont = h("div", {}, h("p", { class: "suave" }, "Claves del SAT que van en cada factura. El sistema sugiere una por material; aquí puedes corregirla por material o por artículo. Son sugerencias: valídalas con tu contador."));
    if (!r) { cont.append(h("p", { class: "suave" }, "Cargando…")); return cont; }
    if (Object.keys(r.cobertura || {}).length) cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "Cobertura"), Object.entries(r.cobertura).map(([k, v]) => dato(k.replace(/_/g, " "), v))));
    (r.materiales || []).forEach((m) => cont.append(h("div", { class: "tarjeta" }, h("b", {}, m.material + " · " + m.nombre), dato("Tubo", m.clave_tubo), dato("Codo", m.clave_codo), dato("Accesorio", m.clave_accesorio),
      m.ajuste_usuario ? h("span", { class: "etiqueta info" }, "Ajustado: " + m.ajuste_usuario) : h("div", { class: "nota-linea" }, "Confianza " + m.confianza))));
    const ref = h("input", { value: s.ref, placeholder: s.alcance === "material" ? "Número de material (1 carácter)" : "Código del artículo (4 caracteres)", autocapitalize: "characters", oninput: (ev) => { s.ref = ev.target.value; } });
    const clave = h("input", { value: s.clave, inputmode: "numeric", placeholder: "Clave producto/servicio (8 dígitos)", oninput: (ev) => { s.clave = ev.target.value; } });
    const unidad = h("input", { value: s.unidad, placeholder: "Clave de unidad (H87 pieza, MTR metro…) — opcional", autocapitalize: "characters", oninput: (ev) => { s.unidad = ev.target.value; } });
    cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "Corregir una clave"), subtabs([["material", "Por material"], ["producto", "Por artículo"]], s.alcance, (a) => { s.alcance = a; T.repintar(); }),
      h("div", { class: "sep" }), ref, h("div", { class: "sep" }), clave, h("div", { class: "sep" }), unidad, h("div", { class: "sep" }),
      h("div", { class: "fila" }, h("button", { class: "btn", style: "flex:1", onclick: async () => {
        if (!s.ref.trim() || s.clave.trim().length !== 8) { aviso("Escribe el material/artículo y una clave de 8 dígitos", true); return; }
        try { await api("PUT", "/sat/ajustes", { alcance: s.alcance, ref: s.ref.trim().toUpperCase(), clave: s.clave.trim(), unidad: s.unidad.trim().toUpperCase() }); aviso("Clave guardada"); cargarSat(); } catch (e) { aviso(e.message, true); }
      } }, "Guardar"), h("button", { class: "btn sec", style: "flex:1", onclick: async () => {
        if (!s.ref.trim()) { aviso("Escribe el material o artículo", true); return; }
        try { await api("DELETE", "/sat/ajustes/" + s.alcance + "/" + encodeURIComponent(s.ref.trim().toUpperCase())); aviso("Ajuste quitado"); cargarSat(); } catch (e) { aviso(e.message, true); }
      } }, "Quitar ajuste"))));
    const q = h("input", { value: s.consulta, placeholder: "Código del artículo (4 caracteres)", autocapitalize: "characters", oninput: (ev) => { if (ev.target.value.length === 4) consultarClave(ev.target.value); else s.consulta = ev.target.value; } });
    const c = s.consultado;
    cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "¿Qué clave lleva un artículo?"), q,
      c ? h("div", { style: "margin-top:8px" }, dato("Clave", c.clave_prod_serv), h("div", { class: "suave" }, c.descripcion), dato("Unidad", c.clave_unidad + " " + c.unidad), dato("Origen", c.origen)) : null));
    return cont;
  }

  // ------------------------------------------------------------------ Facturación
  const F = () => (E.fac = E.fac || { desde: "", hasta: "", tipo: "facturas", formato: "xlsx", marcar: false, todas: false });
  async function cargarFacturacion() {
    const f = F();
    try { f.pend = await api("GET", "/facturacion/pendiente?desde=" + encodeURIComponent(f.desde) + "&hasta=" + encodeURIComponent(f.hasta)); } catch (e) { aviso(e.message, true); }
    if (E.pestana === "facturacion") T.repintar();
  }
  async function exportar() {
    const f = F();
    if (f.marcar && !(await confirmar("Marcar como exportadas", "Las ventas incluidas ya no volverán a salir en próximas exportaciones (salvo que actives «reexportar»). ¿Continuar?"))) return;
    aviso("Generando archivos…");
    try {
      const cuerpo = { tipo: f.tipo, formato: f.formato, marcar: f.marcar, todas: f.todas, desde: f.desde || null, hasta: f.hasta || null };
      if (f.marcar) cuerpo.solicitud_id = uuid();
      abrirArchivo(await bajarBlob("POST", "/facturacion/exportar", cuerpo), "facturacion.zip");
      if (f.marcar) cargarFacturacion();
    } catch (e) { aviso(e.message, true); }
  }
  function periodo(titulo, p) { return h("div", { class: "tarjeta" }, h("h3", {}, titulo), dato("Ventas", p.ventas), dato("Subtotal", dinero(p.subtotal)), dato("IVA", dinero(p.iva)), dato("Total", dinero(p.total))); }
  function vistaFacturacion() {
    const f = F(), p = f.pend;
    const cont = h("div", {}, h("p", { class: "suave" }, "Prepara los archivos para timbrar en tu herramienta de facturación. Esta app NO timbra: genera los datos y los comparte."),
      h("div", { class: "fila" }, h("div", { class: "crece" }, h("label", {}, "Desde"), h("input", { type: "date", value: f.desde, onchange: (ev) => { f.desde = ev.target.value; cargarFacturacion(); } })),
        h("div", { class: "crece" }, h("label", {}, "Hasta"), h("input", { type: "date", value: f.hasta, onchange: (ev) => { f.hasta = ev.target.value; cargarFacturacion(); } }))), h("div", { class: "sep" }));
    if (p) cont.append(periodo("Pendiente de factura (clientes que la pidieron)", p.factura), periodo("Público en general", p.publico));
    else cont.append(h("p", { class: "suave" }, "Cargando…"));
    const op = (k, ops) => h("select", { onchange: (ev) => { f[k] = ev.target.value; } }, ops.map(([v, t]) => h("option", { value: v, selected: v === f[k] }, t)));
    cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "Exportar"), op("tipo", [["facturas", "Facturas de clientes"], ["publico", "Público en general"]]), h("div", { class: "sep" }), op("formato", [["xlsx", "Excel"], ["csv", "CSV"]]), h("div", { class: "sep" }),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: f.marcar, onchange: (ev) => { f.marcar = ev.target.checked; } }), " Marcar como exportadas (para no repetirlas)"),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: f.todas, onchange: (ev) => { f.todas = ev.target.checked; } }), " Incluir también las ya exportadas (reexportar)"),
      h("div", { class: "sep" }), h("button", { class: "btn ancho", onclick: exportar }, "Generar y descargar (.zip)")));
    if (p && (p.cortes || []).length) cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "Cortes anteriores"), p.cortes.slice(0, 15).map((c) => h("div", { class: "nota-linea" }, Object.entries(c).map(([k, v]) => k + ": " + v).join(" · ")))));
    return cont;
  }

  // ------------------------------------------------------------------ Negocio (nombre, IVA, descuento, ticket y logo)
  async function cargarNegocio() {
    try { const n = await api("GET", "/negocio"); E.neg = n; E.marca = { programa: n.nombre_programa || "TlapOS", negocio: n.nombre || "", version: n.logo_version || "", datos: n }; } catch (e) { aviso(e.message, true); }
    if (E.pestana === "negocio") T.repintar();
  }
  function vistaNegocio() {
    const n = E.neg;
    if (!n) return h("p", { class: "suave" }, "Cargando…");
    const editar = E.yo.rol === "root";
    const campo = (k, etiqueta, extra) => [h("label", {}, etiqueta), h("input", Object.assign({ id: "neg_" + k, value: n[k] ?? "", disabled: !editar }, extra || {}))];
    const v = (k) => document.getElementById("neg_" + k).value;
    const file = h("input", { type: "file", accept: "image/*", style: "display:none", onchange: async (ev) => {
      const arch = ev.target.files[0]; if (!arch) return;
      try { const nuevo = await api("PUT", "/negocio/logo", { imagen_base64: await T.archivoBase64(arch) }); E.neg = nuevo; aviso("Logo guardado"); T.pintarMarca(); } catch (e) { aviso(e.message, true); }
    } });
    return h("div", {}, h("div", { class: "tarjeta" }, h("h3", {}, editar ? "Negocio (se guarda en el servidor para todos)" : "Negocio (lo define el root)"),
      h("div", { class: "fila" }, E.logoUrl ? h("img", { src: E.logoUrl, style: "height:56px;max-width:140px;object-fit:contain" }) : h("span", { class: "suave" }, "(sin logo)"),
        editar ? h("div", { class: "crece", style: "text-align:right" }, file, h("button", { class: "btn sec mini", onclick: () => file.click() }, "Elegir logo…"), " ",
          h("button", { class: "btn sec mini", disabled: !E.logoUrl, onclick: async () => { try { E.neg = await api("DELETE", "/negocio/logo"); aviso("Logo quitado"); T.pintarMarca(); } catch (e) { aviso(e.message, true); } } }, "Quitar")) : null),
      campo("nombre_programa", "Nombre del programa"), campo("nombre", "Nombre del negocio"), campo("direccion", "Dirección"), campo("telefono", "Teléfono", { type: "tel" }), campo("rfc", "RFC"), campo("cp", "C.P."),
      h("div", { class: "fila" }, h("div", { class: "crece" }, h("label", {}, "IVA %"), h("input", { id: "neg_iva", type: "number", step: "any", value: Math.round((n.iva_tasa ?? 0.16) * 10000) / 100, disabled: !editar })),
        h("div", { class: "crece" }, h("label", {}, "Descuento en efectivo %"), h("input", { id: "neg_desc", type: "number", step: "any", value: Math.round((n.descuento_efectivo ?? 0.08) * 10000) / 100, disabled: !editar }))),
      h("label", {}, "Ancho del ticket"), h("select", { id: "neg_ancho", disabled: !editar }, [58, 80].map((a) => h("option", { value: a, selected: a === n.ticket_ancho }, a + " mm"))),
      editar ? h("div", {}, h("div", { class: "sep" }), h("button", { class: "btn ancho", onclick: async () => {
        const iva = num(document.getElementById("neg_iva").value), desc = num(document.getElementById("neg_desc").value);
        if (iva === null || desc === null) { aviso("IVA y descuento deben ser números", true); return; }
        try {
          E.neg = await api("PUT", "/negocio", { nombre_programa: v("nombre_programa"), nombre: v("nombre"), direccion: v("direccion"), telefono: v("telefono"), rfc: v("rfc"), cp: v("cp"),
            iva_tasa: iva / 100, descuento_efectivo: desc / 100, ticket_ancho: parseInt(document.getElementById("neg_ancho").value, 10) });
          aviso("Guardado"); T.pintarMarca();
        } catch (e) { aviso(e.message, true); }
      } }, "Guardar negocio")) : h("p", { class: "suave" }, "Solo el root puede cambiar estos datos.")));
  }

  T.registrar({ id: "sat", titulo: "Claves SAT", icono: "📑", grupo: "Administración", local: true, vista: vistaSat, cargar: cargarSat });
  T.registrar({ id: "facturacion", titulo: "Facturación", icono: "🏦", grupo: "Administración", local: true, vista: vistaFacturacion, cargar: cargarFacturacion });
  T.registrar({ id: "negocio", titulo: "Negocio y logo", icono: "🏪", grupo: "Administración", local: true, vista: vistaNegocio, cargar: cargarNegocio });
});
