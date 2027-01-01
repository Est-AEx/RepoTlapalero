/* TlapOS web · Catálogo (explorar por material/tipo/medida, ficha con foto), Precios (uno por uno y cambios masivos con vista previa) y Códigos de fabricantes. */
"use strict";
(window.TLAP_MODULOS = window.TLAP_MODULOS || []).push(function (T) {
  const { h, api, aviso, hoja, formulario, confirmar, dinero, num, uuid, E, subtabs } = T;

  // Selector material → tipo → medida (lo usan Catálogo y Precios). ``est`` guarda la elección y ``alCambiar`` recarga.
  async function cargarArbol(est) {
    try {
      if (!est.materiales) est.materiales = await api("GET", "/catalogo/materiales");
      est.subtipos = est.material ? await api("GET", "/catalogo/subtipos?material=" + encodeURIComponent(est.material)) : [];
      est.medidas = est.material && est.subtipo ? await api("GET", "/catalogo/medidas?material=" + encodeURIComponent(est.material) + "&subtipo=" + encodeURIComponent(est.subtipo)) : [];
    } catch (e) { aviso(e.message, true); }
  }
  function selectores(est, alCambiar) {
    const sel = (etiqueta, valor, opciones, f) => [h("label", {}, etiqueta), h("select", { onchange: (ev) => f(ev.target.value) }, opciones.map(([k, t]) => h("option", { value: k, selected: k === (valor || "") }, t)))];
    return h("div", {},
      sel("Material", est.material, [["", "Todos"], ...(est.materiales || []).map((m) => [m.clave, (m.titulo || m.nombre) + " (" + m.n_codigos + ")"])], async (v) => { est.material = v; est.subtipo = ""; est.medida = ""; await cargarArbol(est); alCambiar(); }),
      est.material ? sel("Tipo", est.subtipo, [["", "Todos los tipos"], ...(est.subtipos || []).map((s) => [s.clave, s.nombre])], async (v) => { est.subtipo = v; est.medida = ""; await cargarArbol(est); alCambiar(); }) : null,
      est.subtipo ? sel("Medida", est.medida, [["", "Todas las medidas"], ...(est.medidas || []).map((m) => [m.clave, m.texto])], (v) => { est.medida = v; alCambiar(); }) : null);
  }
  const consulta = (est, extra) => "/productos?" + [est.material && "material=" + encodeURIComponent(est.material), est.subtipo && "subtipo=" + encodeURIComponent(est.subtipo), est.medida && "medida=" + encodeURIComponent(est.medida),
    est.texto && "texto=" + encodeURIComponent(est.texto), extra, "limite=300"].filter(Boolean).join("&");

  // ------------------------------------------------------------------ Catálogo
  const C = () => (E.cat = E.cat || { material: "", subtipo: "", medida: "", texto: "", soloExistencia: false });
  async function cargarCatalogo() {
    const c = C();
    await cargarArbol(c);
    try {
      if (c.consulta) { const r = await api("GET", "/buscar?texto=" + encodeURIComponent(c.consulta) + "&limite=80"); c.busqueda = r; c.pagina = null; }
      else if (c.material) { c.pagina = await api("GET", consulta(c, c.soloExistencia ? "solo_con_existencia=true" : "")); c.busqueda = null; }
      else { c.pagina = null; c.busqueda = null; }
    } catch (e) { aviso(e.message, true); }
    if (E.pestana === "catalogo") T.repintar();
  }
  function filaProducto(p) {
    return h("div", { class: "item", onclick: () => ficha(p.codigo) },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, p.nombre), h("div", { class: "suave" }, p.codigo + (p.existencia != null ? " · existencia " + p.existencia : ""))),
      h("div", { style: p.precio > 0 ? "" : "color:var(--mal)" }, p.precio > 0 ? dinero(p.precio) : "Sin precio"));
  }
  function vistaCatalogo() {
    const c = C();
    const q = h("input", { type: "search", placeholder: "Nombre, código o código de barras", value: c.consulta || "", enterkeyhint: "search", autocapitalize: "none" });
    q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { c.consulta = q.value.trim(); cargarCatalogo(); } });
    const cont = h("div", {}, h("div", { class: "fila" }, h("div", { class: "crece" }, q), h("button", { class: "btn", onclick: () => { c.consulta = q.value.trim(); cargarCatalogo(); } }, "Buscar"),
      h("button", { class: "btn sec", onclick: () => T.camara("Escanear producto", async (t) => { c.consulta = t; cargarCatalogo(); }) }, "📷")));
    if (c.consulta) {
      cont.append(h("div", { class: "sep" }), h("div", { class: "fila" }, h("div", { class: "crece suave" }, "Resultados de «" + c.consulta + "»"), h("button", { class: "btn sec mini", onclick: () => { c.consulta = ""; cargarCatalogo(); } }, "Limpiar")));
      const l = h("div", { class: "tarjeta" });
      if (!c.busqueda) l.append(h("p", { class: "suave" }, "Buscando…"));
      else { if (c.busqueda.mensaje) l.append(h("p", { class: "suave" }, c.busqueda.mensaje)); if (!c.busqueda.coincidencias.length) l.append(h("p", {}, "Sin resultados")); c.busqueda.coincidencias.forEach((p) => l.append(filaProducto(p))); }
      cont.append(l);
      return cont;
    }
    cont.append(h("div", { class: "tarjeta", style: "margin-top:8px" }, h("h3", {}, "Explorar"), selectores(c, cargarCatalogo),
      c.material ? h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: c.soloExistencia, onchange: (ev) => { c.soloExistencia = ev.target.checked; cargarCatalogo(); } }), " Solo con existencia") : null));
    if (!c.material) cont.append(h("p", { class: "suave" }, "Escribe una búsqueda o elige un material para explorar."));
    else if (!c.pagina) cont.append(h("p", { class: "suave" }, "Cargando…"));
    else {
      cont.append(h("p", { class: "suave" }, c.pagina.total + " artículos" + (c.pagina.total > c.pagina.filas.length ? " (mostrando " + c.pagina.filas.length + ": afina con tipo o medida)" : "")));
      const l = h("div", { class: "tarjeta" }); c.pagina.filas.forEach((p) => l.append(filaProducto(p))); cont.append(l);
    }
    if (E.yo.puede_vender) cont.append(h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => T.catalogoPdf() }, "Generar catálogo en PDF"));
    return cont;
  }
  async function ficha(codigo) {
    let x;
    try { x = await api("GET", "/productos/" + encodeURIComponent(codigo)); } catch (e) { aviso(e.message, true); return; }
    const c = hoja(h("div", {}));
    const cuerpo = c.querySelector(".hoja");
    let cant = 1;
    const lblCant = h("span", {}, "1");
    cuerpo.replaceChildren(h("h2", {}, x.nombre), h("p", { class: "suave" }, "Código " + x.codigo + (x.clave_mostrar && x.clave_mostrar !== x.codigo ? " · " + x.clave_mostrar : "")),
      h("div", { class: "tarjeta" }, T.dato("Precio (IVA incluido)", x.precio > 0 ? dinero(x.precio) : "Sin precio"), T.dato("En existencia", x.existencia == null ? "no controlado" : x.existencia), x.minimo != null ? T.dato("Mínimo", x.minimo) : null),
      h("div", { class: "fila" }, h("button", { class: "btn sec", style: "flex:1", onclick: () => T.verFoto({ codigo: x.codigo, nombre: x.nombre }) }, "📷 Foto"),
        h("div", { class: "cant" }, h("button", { onclick: () => { cant = Math.max(1, cant - 1); lblCant.textContent = cant; } }, "−"), lblCant, h("button", { onclick: () => { cant += 1; lblCant.textContent = cant; } }, "+")),
        h("button", { class: "btn", style: "flex:1", disabled: !(x.precio > 0), onclick: () => { for (let i = 0; i < cant; i++) T.agregarAlCarrito({ codigo: x.codigo, nombre: x.nombre, precio: x.precio }); c.remove(); T.ir("vender"); } }, "Agregar al carrito")),
      h("div", { class: "sep" }),
      E.yo.puede_vender ? h("button", { class: "btn sec ancho", onclick: () => { c.remove(); fijarPrecio(x.codigo, x.nombre, x.precio); } }, "Cambiar precio") : null,
      x.existencia == null ? h("div", {}, h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: async () => {
        const v = await formulario("Dar de alta en inventario", x.nombre, [{ k: "ex", etiqueta: "Existencia inicial contada", tipo: "number", valor: "0" }], "Dar de alta");
        if (!v) return;
        try { await T.conNota((nota) => api("PUT", "/inventario/" + encodeURIComponent(x.codigo), { existencia: Math.round(num(v.ex) || 0), nota })); aviso("Dado de alta"); c.remove(); ficha(codigo); } catch (e) { if (e.message !== "Cancelado") aviso(e.message, true); }
      } }, "Dar de alta en inventario")) : null,
      x.sat ? h("div", { class: "tarjeta", style: "margin-top:8px" }, h("h3", {}, "SAT"), T.dato("Clave producto/servicio", x.sat.clave_prod_serv), h("div", { class: "suave" }, x.sat.descripcion), T.dato("Unidad", x.sat.clave_unidad + " " + x.sat.unidad), T.dato("Confianza", x.sat.confianza + (x.sat.origen ? " (" + x.sat.origen + ")" : ""))) : null,
      (x.codigos_externos || []).length ? h("div", { class: "tarjeta" }, h("h3", {}, "Códigos de barras de fabricantes"), x.codigos_externos.map((e) => h("div", { class: "suave" }, (e.gtin + " " + (e.marca || "") + " " + (e.descripcion || "")).trim()))) : null,
      h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => c.remove() }, "Cerrar"));
  }
  async function fijarPrecio(codigo, nombre, actual) {
    const v = await formulario("Precio de " + codigo, nombre + "\nPrecio actual: " + (actual > 0 ? dinero(actual) : "sin precio") + ". El precio incluye IVA.", [{ k: "p", etiqueta: "Nuevo precio", tipo: "number" }], "Guardar precio");
    if (!v) return;
    if (!(num(v.p) >= 0) || num(v.p) === null) { aviso("Escribe el precio", true); return; }
    try { await api("PUT", "/precios/" + encodeURIComponent(codigo), { precio: num(v.p), solicitud_id: uuid() }); aviso("Precio guardado (se puede deshacer en Precios)"); } catch (e) { aviso(e.message, true); }
    if (E.pestana === "catalogo") cargarCatalogo(); if (E.pestana === "precios") cargarPrecios();
  }

  // ------------------------------------------------------------------ Precios
  const P = () => (E.pre = E.pre || { material: "", subtipo: "", medida: "", texto: "", sinPrecio: false, modo: "pct", valor: "", tab: "lista" });
  async function cargarPrecios() {
    const p = P();
    await cargarArbol(p);
    try { p.pagina = p.material || p.texto || p.sinPrecio ? await api("GET", consulta(p, p.sinPrecio ? "solo_sin_precio=true" : "")) : null; } catch (e) { aviso(e.message, true); }
    if (E.pestana === "precios") T.repintar();
  }
  async function proponer() {
    const p = P();
    const valor = num(p.valor);
    if (valor === null) { aviso("Escribe el porcentaje o el precio", true); return; }
    if (!p.material && !(p.pagina && p.pagina.filas.length)) { aviso("Elige un material (o busca algo) para saber qué cambiar", true); return; }
    try {
      const body = { modo: p.modo, valor };
      if (p.material || p.subtipo || p.medida) { body.material = p.material || null; body.subtipo = p.subtipo || null; body.medida = p.medida || null; }
      else body.codigos = p.pagina.filas.map((f) => f.codigo);
      p.propuesta = await api("POST", "/precios/propuesta", body);
    } catch (e) { aviso(e.message, true); }
    T.repintar();
  }
  async function aplicar() {
    const p = P();
    const cambios = (p.propuesta || []).filter((x) => x.cambia !== false && x.nuevo !== x.actual);
    if (!cambios.length) { aviso("No hay cambios que aplicar", true); return; }
    if (!(await confirmar("Aplicar cambios de precio", "Se cambiarán " + cambios.length + " precio(s). Se guarda como un lote que puedes deshacer.", true))) return;
    try { const r = await api("POST", "/precios/aplicar", { cambios: cambios.map((x) => ({ codigo: x.codigo, nuevo: x.nuevo })), solicitud_id: uuid() }); aviso(r.cambiados + " precio(s) cambiados (lote " + r.lote + ")"); p.propuesta = null; p.valor = ""; cargarPrecios(); }
    catch (e) { aviso(e.message, true); }
  }
  function vistaPrecios() {
    const p = P();
    const q = h("input", { type: "search", placeholder: "Nombre o código", value: p.texto || "", enterkeyhint: "search", autocapitalize: "none" });
    q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { p.texto = q.value.trim(); cargarPrecios(); } });
    const cont = h("div", {}, subtabs([["lista", "Uno por uno"], ["masivo", "Cambio masivo"]], p.tab, (t) => { p.tab = t; T.repintar(); }));
    cont.append(h("div", { class: "tarjeta" }, h("div", { class: "fila" }, h("div", { class: "crece" }, q), h("button", { class: "btn", onclick: () => { p.texto = q.value.trim(); cargarPrecios(); } }, "Buscar")),
      selectores(p, cargarPrecios), h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: p.sinPrecio, onchange: (ev) => { p.sinPrecio = ev.target.checked; cargarPrecios(); } }), " Solo los que no tienen precio")));
    if (p.tab === "masivo") {
      const valor = h("input", { type: "number", step: "any", inputmode: "decimal", value: p.valor, placeholder: p.modo === "pct" ? "Ej.: 5 (sube 5 %) o -3 (baja 3 %)" : "Precio fijo para todos los de la selección", oninput: (ev) => { p.valor = ev.target.value; } });
      cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "Cambio masivo"), h("p", { class: "suave" }, "Se aplica a lo que elegiste arriba (material, tipo, medida) o, si solo buscaste, a la lista encontrada. Primero ves la vista previa."),
        T.subtabs([["pct", "Por porcentaje"], ["fijo", "Precio fijo"]], p.modo, (m) => { p.modo = m; p.propuesta = null; T.repintar(); }), h("div", { class: "sep" }), valor, h("div", { class: "sep" }),
        h("div", { class: "fila" }, h("button", { class: "btn", style: "flex:1", onclick: proponer }, "Vista previa"),
          h("button", { class: "btn sec", style: "flex:1", onclick: async () => { if (await confirmar("Deshacer", "Se revierte el último lote de cambios de precio. ¿Continuar?", true)) { try { const r = await api("POST", "/precios/deshacer"); aviso(r.revertidos + " precio(s) revertidos"); cargarPrecios(); } catch (e) { aviso(e.message, true); } } } }, "Deshacer último lote"))));
      if (p.propuesta) {
        const cam = p.propuesta.filter((x) => x.cambia !== false && x.nuevo !== x.actual);
        cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "Vista previa: " + cam.length + " cambio(s)"),
          h("table", { class: "tabla" }, h("tr", {}, h("th", {}, "Artículo"), h("th", { class: "num" }, "Antes"), h("th", { class: "num" }, "Después")),
            cam.slice(0, 120).map((x) => h("tr", {}, h("td", {}, x.nombre || x.codigo, h("div", { class: "nota-linea" }, x.codigo)), h("td", { class: "num" }, dinero(x.actual)), h("td", { class: "num" }, dinero(x.nuevo))))),
          cam.length > 120 ? h("p", { class: "suave" }, "…y " + (cam.length - 120) + " más (se aplican todos)") : null, h("div", { class: "sep" }),
          h("button", { class: "btn ancho", disabled: !cam.length, onclick: aplicar }, "Aplicar " + cam.length + " cambio(s)")));
      }
      return cont;
    }
    if (!p.pagina) cont.append(h("p", { class: "suave" }, "Busca por nombre/código o elige un material para ver y editar precios."));
    else {
      cont.append(h("p", { class: "suave" }, p.pagina.total + " artículos" + (p.pagina.total > p.pagina.filas.length ? " (mostrando " + p.pagina.filas.length + ")" : "")));
      const l = h("div", { class: "tarjeta" });
      p.pagina.filas.forEach((f) => l.append(h("div", { class: "item", onclick: () => fijarPrecio(f.codigo, f.nombre, f.precio) },
        h("div", { class: "crece" }, h("div", { class: "nombre" }, f.nombre), h("div", { class: "suave" }, f.codigo)), h("div", { style: f.precio > 0 ? "" : "color:var(--mal)" }, f.precio > 0 ? dinero(f.precio) : "Sin precio"))));
      cont.append(l);
    }
    return cont;
  }

  // ------------------------------------------------------------------ Códigos de barras de fabricantes
  const X = () => (E.ext = E.ext || { texto: "", sinVincular: false });
  async function cargarExternos() {
    const x = X();
    try { x.datos = await api("GET", "/codigos-externos?texto=" + encodeURIComponent(x.texto || "") + (x.sinVincular ? "&solo_sin_vincular=true" : "")); } catch (e) { aviso(e.message, true); }
    if (E.pestana === "externos") T.repintar();
  }
  async function agregarExterno() {
    const v = await formulario("Nuevo código de fabricante", "Código de barras del empaque del fabricante.", [{ k: "codigo", etiqueta: "Código de barras" }, { k: "descripcion", etiqueta: "Descripción" }, { k: "marca", etiqueta: "Marca (opcional)" }, { k: "interno", etiqueta: "Artículo propio al que equivale (4 caracteres, opcional)" }]);
    if (!v) return;
    try { const r = await api("POST", "/codigos-externos", { codigo: v.codigo.trim(), descripcion: v.descripcion.trim(), marca: v.marca.trim(), codigo_interno: v.interno.trim().toUpperCase() }); aviso("Guardado: " + r.gtin); } catch (e) { aviso(e.message, true); }
    cargarExternos();
  }
  async function importarExternos() {
    const arch = await T.elegirArchivo(".csv,text/csv,.txt");
    if (!arch) return;
    let filas;
    try { filas = T.leerCsv(await T.archivoTexto(arch)); } catch (e) { aviso("No se pudo leer el archivo", true); return; }
    if (!filas.length) { aviso("El archivo no tiene filas", true); return; }
    try {
      const sim = await api("POST", "/codigos-externos/importar", { filas, simular: true, fuente: arch.name });
      const resumen = (sim.nuevos || 0) + " nuevos, " + (sim.ya_existian || 0) + " ya existían, " + (sim.conflictos || []).length + " conflictos, " + (sim.invalidos || []).length + " inválidos";
      const k = await confirmar("Importar códigos", "Simulación de «" + arch.name + "» (" + filas.length + " filas):\n" + resumen + (sim.conflictos && sim.conflictos.length ? "\n⚠ Los conflictos NO se guardan (mismo código con datos distintos)." : "") + "\n¿Importar los nuevos?");
      if (!k) return;
      const r = await api("POST", "/codigos-externos/importar", { filas, simular: false, fuente: arch.name });
      aviso("Importados: " + r.nuevos + " nuevos");
    } catch (e) { aviso(e.message, true); }
    cargarExternos();
  }
  function vistaExternos() {
    const x = X(), d = x.datos;
    const q = h("input", { type: "search", placeholder: "Buscar por código, descripción o marca", value: x.texto || "", enterkeyhint: "search" });
    q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { x.texto = q.value.trim(); cargarExternos(); } });
    const cont = h("div", {}, h("div", { class: "fila" }, h("div", { class: "crece" }, q), h("button", { class: "btn", onclick: () => { x.texto = q.value.trim(); cargarExternos(); } }, "Buscar")),
      h("div", { class: "sep" }), h("div", { class: "fila" }, h("button", { class: "btn sec", style: "flex:1", onclick: agregarExterno }, "＋ Agregar"), h("button", { class: "btn sec", style: "flex:1", onclick: importarExternos }, "Importar CSV")),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: x.sinVincular, onchange: (ev) => { x.sinVincular = ev.target.checked; cargarExternos(); } }), " Solo los que no están vinculados"));
    if (!d) { cont.append(h("p", { class: "suave" }, "Cargando…")); return cont; }
    cont.append(h("p", { class: "suave" }, d.total + " códigos · " + d.vinculados + " vinculados · " + d.sin_vincular + " sin vincular"));
    const l = h("div", { class: "tarjeta" });
    if (!d.filas.length) l.append(h("p", { class: "suave" }, "Sin códigos."));
    d.filas.slice(0, 200).forEach((e) => l.append(h("div", { class: "item", onclick: () => externo(e) },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, e.descripcion || e.gtin), h("div", { class: "suave" }, e.gtin + (e.marca ? " · " + e.marca : ""))),
      e.codigo_interno ? h("span", { class: "etiqueta ok" }, e.codigo_interno) : h("span", { class: "etiqueta bajo" }, "sin vincular"))));
    cont.append(l);
    return cont;
  }
  function externo(e) {
    const c = hoja([h("h2", {}, e.descripcion || e.gtin), h("p", { class: "suave" }, e.gtin + (e.marca ? " · " + e.marca : "") + (e.referencia ? " · ref. " + e.referencia : "") + (e.fuente ? " · " + e.fuente : "")),
      h("p", {}, e.codigo_interno ? "Equivale a tu artículo " + e.codigo_interno : "Aún no está vinculado a un artículo tuyo."),
      h("button", { class: "btn ancho", onclick: async () => {
        const v = await formulario("Vincular", "Código de tu artículo (4 caracteres)", [{ k: "i", etiqueta: "Artículo", valor: e.codigo_interno || "" }], "Vincular");
        if (!v) return;
        try { await api("PUT", "/codigos-externos/" + encodeURIComponent(e.gtin) + "/vinculo", { codigo_interno: v.i.trim().toUpperCase() }); aviso("Vinculado"); c.remove(); cargarExternos(); } catch (er) { aviso(er.message, true); }
      } }, e.codigo_interno ? "Cambiar vínculo" : "Vincular a un artículo"),
      e.codigo_interno ? h("button", { class: "btn sec ancho", style: "margin-top:8px", onclick: async () => { try { await api("DELETE", "/codigos-externos/" + encodeURIComponent(e.gtin) + "/vinculo"); aviso("Desvinculado"); c.remove(); cargarExternos(); } catch (er) { aviso(er.message, true); } } }, "Quitar vínculo") : null,
      h("button", { class: "btn peligro ancho", style: "margin-top:8px", onclick: async () => { if (await confirmar("Eliminar", "Se borra este código de barras del fabricante.", true)) { try { await api("DELETE", "/codigos-externos/" + encodeURIComponent(e.gtin)); aviso("Eliminado"); c.remove(); cargarExternos(); } catch (er) { aviso(er.message, true); } } } }, "Eliminar"),
      h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => c.remove() }, "Cerrar")]);
  }

  T.registrar({ id: "catalogo", titulo: "Catálogo", icono: "📚", grupo: "Productos", vista: vistaCatalogo, cargar: cargarCatalogo });
  T.registrar({ id: "precios", titulo: "Precios", icono: "🏷️", grupo: "Productos", local: true, vista: vistaPrecios, cargar: cargarPrecios });
  T.registrar({ id: "externos", titulo: "Códigos de fabricantes", icono: "▥", grupo: "Productos", vista: vistaExternos, cargar: cargarExternos });
});
