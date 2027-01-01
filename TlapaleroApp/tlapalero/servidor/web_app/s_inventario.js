/* TlapOS web · Inventario: existencias, alertas, por pedir, pedidos a proveedores, ingreso de pedidos y sugerencias de stock. */
"use strict";
(window.TLAP_MODULOS = window.TLAP_MODULOS || []).push(function (T) {
  const { h, api, aviso, hoja, formulario, confirmar, pedirNumero, pedirTexto, conNota, dinero, num, uuid, E, subtabs, camara, compartirTexto, fechaCorta } = T;
  const S = () => (E.inv2 = E.inv2 || { tab: "existencias", filtro: "", soloAlertas: false, ultimos: [], ing: { orden: "", lineas: [], nota: "" } });
  const TABS = [["existencias", "Existencias"], ["alertas", "Alertas"], ["porpedir", "Por pedir"], ["pedidos", "Pedidos"], ["ingreso", "Ingreso"], ["sugerencias", "Sugerencias"]];
  const cancelado = () => new T.ErrorApi(0, "Cancelado");
  const mostrarError = (e) => { if (e.message !== "Cancelado") aviso(e.message, true); };

  async function cargar() {
    const s = S();
    try {
      if (s.tab === "existencias") s.inv = await api("GET", "/inventario" + (s.soloAlertas ? "?solo_alertas=true" : ""));
      else if (s.tab === "alertas") s.alertas = await api("GET", "/inventario/alertas");
      else if (s.tab === "porpedir") s.porpedir = await api("GET", "/inventario/pedidos");
      else if (s.tab === "pedidos") s.pedidos = await api("GET", "/pedidos" + (s.soloAbiertos ? "?pendientes=true" : ""));
      else if (s.tab === "ingreso") s.abiertos = await api("GET", "/pedidos?pendientes=true");
      else if (s.tab === "sugerencias") s.sug = await api("GET", "/inventario/sugerencias?solo_cambios=" + (s.sugSoloCambios !== false));
    } catch (e) { aviso(e.message, true); }
    if (E.pestana === "inventario") T.repintar();
  }

  // ------------------------------------------------------------------ existencias
  async function escanear(texto) {
    texto = String(texto || "").trim();
    if (!texto) return;
    const sid = uuid();
    try {
      const r = await conNota((nota) => api("POST", "/inventario/escanear", { codigo: texto, solicitud_id: sid, cantidad: 1, nota }));
      const s = S();
      if (r.ok === false) { aviso(r.mensaje || "No se reconoció el código", true); return; }
      const linea = (r.descripcion || r.codigo) + ": " + (r.antes ?? "–") + " → " + (r.despues ?? "–") + (r.nuevo ? " (alta nueva)" : "");
      s.ultimos.unshift(linea + (r.alerta ? " ⚠ " + r.alerta : "")); s.ultimos = s.ultimos.slice(0, 8);
      aviso(linea);
    } catch (e) { mostrarError(e); }
    cargar();
  }
  async function alta() {
    const v = await formulario("Dar de alta en el inventario", "Escribe el código del artículo (4 caracteres) o su código de barras.", [
      { k: "codigo", etiqueta: "Código" }, { k: "existencia", etiqueta: "Existencia inicial contada", tipo: "number", valor: "0" }, { k: "minimo", etiqueta: "Mínimo propio (vacío = usar el global)", tipo: "number" }], "Dar de alta");
    if (!v) return;
    try {
      let codigo = v.codigo.trim().toUpperCase();
      if (codigo.length !== 4) { const r = await api("GET", "/codigos/resolver?texto=" + encodeURIComponent(v.codigo.trim())); if (!r.reconocido || !r.codigo) throw new T.ErrorApi(400, r.mensaje || "Código no reconocido"); codigo = r.codigo; }
      const min = num(v.minimo);
      await conNota((nota) => api("PUT", "/inventario/" + encodeURIComponent(codigo), { existencia: parseInt(v.existencia || "0", 10) || 0, minimo: min === null ? null : Math.round(min), fijar_minimo: min !== null, nota }));
      aviso("Dado de alta: " + codigo);
    } catch (e) { mostrarError(e); }
    cargar();
  }
  async function minimoGlobal() {
    const n = await pedirNumero("Mínimo global", "Piezas que se consideran «por agotarse» en los artículos sin mínimo propio.", "");
    if (n === null || n < 0) return;
    try { await api("PUT", "/inventario/minimo-global", { valor: n }); aviso("Mínimo global guardado"); } catch (e) { aviso(e.message, true); }
    cargar();
  }
  function vistaExistencias() {
    const s = S();
    const q = h("input", { type: "search", placeholder: "Escanear o escribir código y Enter (+1 a la existencia)", enterkeyhint: "go", autocapitalize: "none", autocorrect: "off" });
    q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { const t = q.value; q.value = ""; escanear(t); } });
    const filtro = h("input", { type: "search", placeholder: "Filtrar la lista por código o nombre", value: s.filtro || "" });
    const lista = h("div", { class: "tarjeta" });
    const pintarLista = () => {
      const f = (s.filtro || "").toLowerCase();
      lista.replaceChildren();
      const filas = (s.inv || []).filter((x) => !f || x.codigo.toLowerCase().includes(f) || (x.descripcion || "").toLowerCase().includes(f));
      if (!s.inv) lista.append(h("p", { class: "suave" }, "Cargando…"));
      else if (!filas.length) lista.append(h("p", { class: "suave" }, "Sin productos controlados. Usa «Dar de alta»."));
      filas.slice(0, 250).forEach((x) => lista.append(h("div", { class: "item", onclick: () => detalle(x) },
        h("div", { class: "crece" }, h("div", { class: "nombre" }, x.descripcion), h("div", { class: "suave" }, x.codigo + (x.nota ? " · 📝 " + x.nota : ""))),
        h("div", { style: "text-align:right" }, h("div", { class: "nombre" }, x.existencia), h("span", { class: "etiqueta " + (x.nivel || "") }, x.nivel || "")))));
      if (filas.length > 250) lista.append(h("p", { class: "suave" }, "Mostrando 250 de " + filas.length + ": afina el filtro."));
    };
    filtro.addEventListener("input", () => { s.filtro = filtro.value; pintarLista(); });
    pintarLista();
    return h("div", {}, q, h("div", { class: "sep" }),
      h("div", { class: "fila" }, h("button", { class: "btn sec", style: "flex:1", onclick: () => camara("Escanear (+1 por lectura)", escanear) }, "📷 Cámara"),
        h("button", { class: "btn sec", style: "flex:1", onclick: alta }, "＋ Dar de alta"), h("button", { class: "btn sec", style: "flex:1", onclick: minimoGlobal }, "Mínimo global")),
      s.ultimos.length ? h("div", { class: "tarjeta", style: "margin-top:8px" }, h("h3", {}, "Últimos escaneos"), s.ultimos.map((u) => h("div", { class: "suave" }, u))) : null,
      h("div", { class: "sep" }), filtro, h("div", { class: "sep" }),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: s.soloAlertas, onchange: (ev) => { s.soloAlertas = ev.target.checked; cargar(); } }), " Solo lo que se está agotando"),
      h("div", { class: "sep" }), lista);
  }
  function detalle(x) {
    const c = hoja([h("h2", {}, x.descripcion), h("p", { class: "suave" }, x.codigo + " · existencia " + x.existencia + " · mínimo " + (x.minimo ?? "global") + (x.minimo_propio ? " (propio)" : "") + (x.gran_venta ? " · gran venta " + x.gran_venta : "")),
      x.nota ? h("div", { class: "tarjeta" }, "📝 " + x.nota) : null,
      h("div", { class: "fila" },
        h("button", { class: "btn", style: "flex:1", onclick: () => { c.remove(); mover(x, +1); } }, "＋ Entrada"),
        h("button", { class: "btn sec", style: "flex:1", onclick: () => { c.remove(); mover(x, -1); } }, "－ Salida")),
      h("div", { class: "sep" }),
      h("div", { class: "fila" },
        h("button", { class: "btn sec", style: "flex:1", onclick: () => { c.remove(); contar(x); } }, "Contar"),
        h("button", { class: "btn sec", style: "flex:1", onclick: () => { c.remove(); editarNota(x); } }, "Nota"),
        h("button", { class: "btn sec", style: "flex:1", onclick: () => { c.remove(); minimo(x); } }, "Mínimo")),
      h("div", { class: "sep" }),
      h("button", { class: "btn sec ancho", onclick: () => movimientos(x) }, "Ver movimientos"),
      h("div", { class: "sep" }),
      h("button", { class: "btn sec ancho", onclick: async () => { if (await confirmar("Dejar de controlar", "Se quita " + x.codigo + " del inventario controlado (el historial se conserva).", true)) { c.remove(); try { await api("DELETE", "/inventario/" + encodeURIComponent(x.codigo)); aviso("Quitado del control"); } catch (e) { aviso(e.message, true); } cargar(); } } }, "Dejar de controlar"),
      h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => c.remove() }, "Cerrar")]);
  }
  async function movimientos(x) {
    try {
      const l = await api("GET", "/inventario/" + encodeURIComponent(x.codigo) + "/movimientos");
      hoja([h("h2", {}, "Movimientos · " + x.codigo), l.length ? h("table", { class: "tabla" }, h("tr", {}, h("th", {}, "Fecha"), h("th", { class: "num" }, "±"), h("th", { class: "num" }, "Queda"), h("th", {}, "Motivo")),
        l.slice(0, 80).map((m) => h("tr", {}, h("td", {}, T.fechaCorta(m.fecha)), h("td", { class: "num" }, (m.delta > 0 ? "+" : "") + m.delta), h("td", { class: "num" }, m.resultante), h("td", {}, m.motivo)))) : h("p", { class: "suave" }, "Sin movimientos")]);
    } catch (e) { aviso(e.message, true); }
  }
  async function mover(x, signo) {
    const n = await pedirNumero(signo > 0 ? "Entrada" : "Salida", x.descripcion + "\n¿Cuántas piezas?", 1);
    if (n === null || n <= 0) return;
    const sid = uuid();
    try {
      const r = await conNota((nota) => api("POST", "/inventario/" + encodeURIComponent(x.codigo) + "/ajuste", { delta: signo * n, motivo: signo > 0 ? "entrada (web)" : "salida (web)", solicitud_id: sid, nota }));
      aviso("Existencia: " + r.existencia + (r.alerta ? " ⚠ " + r.alerta.texto : ""));
    } catch (e) { mostrarError(e); }
    cargar();
  }
  async function contar(x) {
    const n = await pedirNumero("Conteo", x.descripcion + "\nExistencia real contada:", x.existencia);
    if (n === null || n < 0) return;
    try { const r = await conNota((nota) => api("PUT", "/inventario/" + encodeURIComponent(x.codigo), { existencia: n, motivo: "conteo (web)", nota })); aviso("Existencia: " + r.existencia); }
    catch (e) { mostrarError(e); }
    cargar();
  }
  async function editarNota(x) {
    const n = await pedirTexto("Nota del producto", x.descripcion, x.nota || "Ej.: estante 3, fondo");
    if (n === null) return;
    try { await api("PUT", "/inventario/" + encodeURIComponent(x.codigo) + "/nota", { nota: n }); aviso("Nota guardada"); } catch (e) { aviso(e.message, true); }
    cargar();
  }
  async function minimo(x) {
    const v = await formulario("Mínimo de " + x.codigo, "Piezas que disparan la alerta. Déjalo vacío para usar el mínimo global.", [{ k: "min", etiqueta: "Mínimo propio", tipo: "number", valor: x.minimo_propio ? x.minimo : "" }]);
    if (!v) return;
    const m = num(v.min);
    try { await api("PUT", "/inventario/" + encodeURIComponent(x.codigo), { minimo: m === null ? null : Math.round(m), fijar_minimo: true, motivo: "mínimo (web)" }); aviso("Mínimo guardado"); } catch (e) { aviso(e.message, true); }
    cargar();
  }

  // ------------------------------------------------------------------ alertas
  function vistaAlertas() {
    const l = S().alertas;
    const cont = h("div", {});
    if (!l) return h("p", { class: "suave" }, "Cargando…");
    if (!l.length) return h("div", { class: "tarjeta" }, h("p", {}, "Sin alertas: todo en nivel."));
    cont.append(h("button", { class: "btn ancho", onclick: async () => {
      const lineas = l.filter((a) => a.cantidad_sugerida > 0).map((a) => ({ codigo: a.codigo, cantidad: a.cantidad_sugerida }));
      if (!lineas.length) { aviso("No hay cantidades sugeridas", true); return; }
      if (!(await confirmar("Crear pedido", "Se creará un pedido con " + lineas.length + " artículo(s) y la cantidad sugerida de cada uno. ¿Continuar?"))) return;
      try { const o = await api("POST", "/pedidos", { lineas, nota: "desde alertas (web)" }); aviso("Pedido #" + o.id + " creado"); S().tab = "pedidos"; cargar(); } catch (e) { aviso(e.message, true); }
    } }, "Crear pedido con las cantidades sugeridas"), h("div", { class: "sep" }));
    const t = h("div", { class: "tarjeta" });
    l.forEach((a) => t.append(h("div", { class: "item" },
      h("span", { class: "etiqueta " + (a.nivel === "agotado" ? "agotado" : "bajo") }, a.nivel === "agotado" ? "Agotado" : "Por agotarse"),
      h("div", { class: "crece" }, h("div", { class: "nombre" }, a.descripcion), h("div", { class: "suave" }, a.codigo + " · mínimo " + a.minimo + " · sugerido pedir " + a.cantidad_sugerida)),
      h("b", {}, a.existencia))));
    cont.append(t);
    return cont;
  }

  // ------------------------------------------------------------------ por pedir
  async function crearPedidoDeLista() {
    let provs = [];
    try { provs = await api("GET", "/proveedores"); } catch (e) { /* por la VPN no hay lista de proveedores */ }
    const v = await formulario("Crear pedido a proveedor", "Se incluyen los artículos «por pedir» de la lista.", [
      { k: "prov", etiqueta: "Proveedor", opciones: [["", "Sin proveedor"], ...provs.map((p) => [p.id, p.nombre])] }, { k: "nota", etiqueta: "Nota (opcional)" }], "Crear pedido");
    if (!v) return;
    try { const o = await api("POST", "/pedidos", { proveedor_id: v.prov ? Number(v.prov) : null, nota: v.nota }); aviso("Pedido #" + o.id + " creado"); S().tab = "pedidos"; cargar(); }
    catch (e) { aviso(e.message, true); }
  }
  function vistaPorPedir() {
    const l = S().porpedir;
    if (!l) return h("p", { class: "suave" }, "Cargando…");
    const cont = h("div", {}, h("button", { class: "btn ancho", disabled: !l.some((p) => p.estado === "pendiente"), onclick: crearPedidoDeLista }, "Crear pedido a proveedor con esta lista"), h("div", { class: "sep" }));
    if (!l.length) cont.append(h("div", { class: "tarjeta" }, h("p", { class: "suave" }, "Nada por pedir.")));
    l.forEach((p) => {
      const cant = h("input", { type: "number", value: p.cantidad, style: "width:90px", inputmode: "numeric" });
      cont.append(h("div", { class: "tarjeta" },
        h("div", { class: "fila" }, h("div", { class: "crece" }, h("div", { class: "nombre" }, p.descripcion || p.codigo), h("div", { class: "suave" }, p.codigo + " · existencia " + p.existencia + " · mínimo " + p.minimo + (p.motivo ? " · " + p.motivo : ""))),
          h("span", { class: "etiqueta " + (p.estado === "pendiente" ? "bajo" : "info") }, p.estado === "pendiente" ? "Por pedir" : "Pedido")),
        h("div", { class: "fila", style: "margin-top:6px" }, h("label", { style: "margin:0" }, "Cantidad"), cant,
          h("button", { class: "btn sec mini", onclick: async () => { try { await api("PUT", "/inventario/pedidos/" + encodeURIComponent(p.codigo) + "/cantidad", { cantidad: parseInt(cant.value, 10) }); aviso("Cantidad guardada"); cargar(); } catch (e) { aviso(e.message, true); } } }, "Guardar")),
        h("div", { class: "fila", style: "margin-top:6px; flex-wrap:wrap" },
          h("button", { class: "btn sec mini", onclick: async () => { try { await api("POST", "/inventario/pedidos/" + encodeURIComponent(p.codigo) + "/marcar", { hecho: p.estado === "pendiente" }); cargar(); } catch (e) { aviso(e.message, true); } } }, p.estado === "pendiente" ? "Marcar como pedido" : "Desmarcar"),
          p.estado !== "pendiente" ? h("button", { class: "btn sec mini", onclick: async () => { const n = await pedirNumero("Recibido", (p.descripcion || p.codigo) + "\nPiezas que llegaron:", p.cantidad); if (n === null || n <= 0) return; try { const r = await conNota((nota) => api("POST", "/inventario/" + encodeURIComponent(p.codigo) + "/recibir", { cantidad: n, nota })); aviso("Existencia: " + r.existencia); } catch (e) { mostrarError(e); } cargar(); } }, "Ya llegó") : null,
          h("button", { class: "btn sec mini", onclick: async () => { try { await api("DELETE", "/inventario/pedidos/" + encodeURIComponent(p.codigo)); cargar(); } catch (e) { aviso(e.message, true); } } }, "Quitar"))));
    });
    return cont;
  }

  // ------------------------------------------------------------------ pedidos a proveedores
  function vistaPedidos() {
    const s = S(), l = s.pedidos;
    const cont = h("div", {}, h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: !!s.soloAbiertos, onchange: (ev) => { s.soloAbiertos = ev.target.checked; cargar(); } }), " Solo los pendientes de llegar"), h("div", { class: "sep" }));
    if (!l) { cont.append(h("p", { class: "suave" }, "Cargando…")); return cont; }
    if (!l.length) cont.append(h("div", { class: "tarjeta" }, h("p", { class: "suave" }, "Sin pedidos.")));
    l.forEach((o) => cont.append(h("div", { class: "tarjeta" }, h("div", { class: "item", style: "border:0;padding:0", onclick: () => pedido(o.id) },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, "Pedido #" + o.id + " · " + (o.proveedor || "sin proveedor")), h("div", { class: "suave" }, fechaCorta(o.fecha) + " · " + o.lineas + " artículo(s)" + (o.faltan_total ? " · faltan " + o.faltan_total : ""))),
      h("span", { class: "etiqueta " + (o.etiqueta === "FALTÓ MATERIAL" ? "bajo" : o.estado === "abierta" ? "info" : "ok") }, o.etiqueta || o.estado)))));
    return cont;
  }
  async function pedido(id) {
    let o;
    try { o = await api("GET", "/pedidos/" + id); } catch (e) { aviso(e.message, true); return; }
    const c = hoja(h("div", {}));
    const cuerpo = c.querySelector(".hoja");
    cuerpo.replaceChildren(h("h2", {}, "Pedido #" + o.id + " · " + (o.proveedor || "sin proveedor")),
      h("p", { class: "suave" }, fechaCorta(o.fecha) + (o.nota ? " · " + o.nota : "") + " · " + (o.etiqueta || o.estado)),
      h("table", { class: "tabla" }, h("tr", {}, h("th", {}, "Artículo"), h("th", { class: "num" }, "Ped."), h("th", { class: "num" }, "Rec."), h("th", { class: "num" }, "Falta")),
        o.renglones.map((r) => h("tr", {}, h("td", {}, (r.descripcion || r.codigo) + (r.no_pedido ? " (fuera de pedido)" : ""), h("div", { class: "nota-linea" }, r.codigo)), h("td", { class: "num" }, r.pedida), h("td", { class: "num" }, r.recibida), h("td", { class: "num" }, (r.faltan ? r.faltan : "") + (r.de_mas ? " +" + r.de_mas : ""))))),
      o.log && o.log.length ? h("div", { class: "tarjeta", style: "margin-top:8px" }, h("h3", {}, "Registro"), o.log.map((e) => h("div", { class: "nota-linea" }, fechaCorta(e.fecha) + " · " + e.tipo + (e.codigo ? " " + e.codigo : "") + (e.cantidad ? " ×" + e.cantidad : "") + (e.detalle ? " — " + e.detalle : "")))) : null,
      h("div", { class: "sep" }),
      o.estado === "abierta" ? h("div", {},
        h("button", { class: "btn ancho", onclick: () => { c.remove(); const s = S(); s.tab = "ingreso"; s.ing.orden = String(o.id); cargar(); } }, "Ingresar la mercancía de este pedido"), h("div", { class: "sep" }),
        h("div", { class: "fila" },
          h("button", { class: "btn sec", style: "flex:1", onclick: async () => { if (await confirmar("Dar por cerrado", "El pedido se cierra aunque falte material (el proveedor ya no lo surtirá). Queda anotado.")) { try { await api("POST", "/pedidos/" + o.id + "/cerrar", { motivo: "cerrado desde la web" }); aviso("Pedido cerrado"); c.remove(); cargar(); } catch (e) { aviso(e.message, true); } } } }, "Dar por cerrado"),
          h("button", { class: "btn sec", style: "flex:1", onclick: async () => { if (await confirmar("Cancelar pedido", "Solo se puede si aún no llegó nada. ¿Cancelarlo?", true)) { try { await api("POST", "/pedidos/" + o.id + "/cancelar", { motivo: "cancelado desde la web" }); aviso("Pedido cancelado"); c.remove(); cargar(); } catch (e) { aviso(e.message, true); } } } }, "Cancelar pedido"))) : null,
      o.faltan_total ? h("button", { class: "btn sec ancho", style: "margin-top:8px", onclick: async () => {
        try { const rc = await api("GET", "/pedidos/recordatorios"); const r = rc.find((x) => x.orden_id === o.id); if (r) compartirTexto(r.texto, "Recordatorio a " + r.proveedor); else aviso("No hay recordatorio para este pedido", true); } catch (e) { aviso(e.message, true); }
      } }, "Enviar recordatorio al proveedor") : null,
      h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => c.remove() }, "Cerrar"));
  }

  // ------------------------------------------------------------------ ingreso de pedidos (llegada de mercancía)
  async function agregarLectura(texto) {
    texto = String(texto || "").trim();
    if (!texto) return;
    const ing = S().ing;
    try {
      const r = await api("GET", "/codigos/resolver?texto=" + encodeURIComponent(texto));
      if (!r.reconocido || !r.codigo) { aviso(r.mensaje || "No se reconoció «" + texto + "»", true); return; }
      const f = ing.lineas.find((x) => x.codigo === r.codigo);
      if (f) f.cantidad += 1; else ing.lineas.push({ codigo: r.codigo, descripcion: r.descripcion || r.codigo, cantidad: 1 });
      aviso("+1 " + (r.descripcion || r.codigo));
    } catch (e) { aviso(e.message, true); }
    T.repintar();
  }
  async function registrarLlegada() {
    const ing = S().ing;
    if (!ing.lineas.length) { aviso("Escanea o escribe lo que llegó", true); return; }
    if (!ing.sid) ing.sid = uuid();
    const notas = {};
    try {
      for (;;) {
        try {
          const r = await api("POST", "/recepciones", { solicitud_id: ing.sid, nota: ing.nota || "", orden_id: ing.orden ? Number(ing.orden) : null, notas,
            lineas: ing.lineas.map((x) => ({ codigo: x.codigo, cantidad: x.cantidad })) });
          ing.lineas = []; ing.nota = ""; ing.sid = null;
          resumenLlegada(r); cargar(); return;
        } catch (e) {
          if (e.estado === 409 && e.detalle && e.detalle.codigo === "nota_requerida") {
            for (const p of e.detalle.productos || []) {
              const n = await pedirTexto("Nota del producto", (e.detalle.detalle || "Este producto necesita una nota") + "\n" + p.codigo + " " + p.descripcion, "Ej.: estante 3, fondo", true);
              if (n === null) throw cancelado();
              notas[p.codigo] = n;
            }
            continue;
          }
          throw e;
        }
      }
    } catch (e) { mostrarError(e); }
  }
  function resumenLlegada(r) {
    const c = hoja([h("h2", {}, r.repetida ? "Esta llegada ya estaba registrada" : "Llegada registrada"),
      r.orden_id ? h("p", { class: "suave" }, "Pedido #" + r.orden_id + (r.completa === true ? " · COMPLETO" : r.completa === false ? " · sigue abierto (falta material)" : "")) : h("p", { class: "suave" }, "Sin pedido asociado"),
      h("table", { class: "tabla" }, r.lineas.map((l) => h("tr", {}, h("td", {}, (l.descripcion || l.codigo) + (l.no_pedido ? " (fuera de pedido)" : "")), h("td", { class: "num" }, "+" + l.cantidad), h("td", { class: "num suave" }, (l.antes ?? "") + (l.despues != null ? " → " + l.despues : ""))))),
      (r.faltantes || []).length ? h("div", { class: "tarjeta" }, h("h3", {}, "Faltó material"), r.faltantes.map((f) => h("div", {}, "• " + f.faltan + " × " + (f.descripcion || f.codigo)))) : null,
      (r.de_mas || []).length ? h("div", { class: "tarjeta" }, h("h3", {}, "Llegó de más"), r.de_mas.map((f) => h("div", {}, "• " + f.de_mas + " × " + (f.descripcion || f.codigo)))) : null,
      (r.alertas || []).map((a) => h("p", { class: "suave" }, "⚠ " + a.texto)),
      h("button", { class: "btn ancho", onclick: () => c.remove() }, "Listo")]);
  }
  function vistaIngreso() {
    const s = S(), ing = s.ing;
    const sel = h("select", { onchange: (ev) => { ing.orden = ev.target.value; ing.sid = null; } },
      [h("option", { value: "" }, "Sin pedido (entrada suelta)"), (s.abiertos || []).map((o) => h("option", { value: o.id, selected: String(o.id) === String(ing.orden) }, "#" + o.id + " · " + (o.proveedor || "sin proveedor") + " · " + T.fechaCorta(o.fecha)))]);
    const q = h("input", { type: "search", placeholder: "Escanear o escribir código y Enter (+1)", autocapitalize: "none", autocorrect: "off", enterkeyhint: "go" });
    q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") { const t = q.value; q.value = ""; agregarLectura(t); } });
    const lista = h("div", { class: "tarjeta" }, h("h3", {}, "Lo que llegó"));
    if (!ing.lineas.length) lista.append(h("p", { class: "suave" }, "Aún nada. Cada lectura suma 1."));
    ing.lineas.forEach((x) => lista.append(h("div", { class: "item" },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, x.descripcion), h("div", { class: "suave" }, x.codigo)),
      h("div", { class: "cant" },
        h("button", { onclick: () => { x.cantidad -= 1; if (x.cantidad <= 0) ing.lineas = ing.lineas.filter((y) => y !== x); ing.sid = null; T.repintar(); } }, "−"),
        h("span", {}, x.cantidad), h("button", { onclick: () => { x.cantidad += 1; ing.sid = null; T.repintar(); } }, "+")))));
    return h("div", {}, h("p", { class: "suave" }, "Elige el pedido que llegó (o ninguno), escanea lo que trae el proveedor y registra. Se compara contra lo pedido: de más, faltante o fuera de pedido."),
      h("label", {}, "Pedido"), sel, h("div", { class: "sep" }), q, h("div", { class: "sep" }),
      h("button", { class: "btn sec ancho", onclick: () => camara("Ingreso de pedidos", agregarLectura) }, "📷 Escanear con la cámara"), h("div", { class: "sep" }), lista,
      h("label", {}, "Nota de la llegada (opcional)"), h("input", { value: ing.nota || "", oninput: (ev) => { ing.nota = ev.target.value; } }), h("div", { class: "sep" }),
      h("button", { class: "btn ancho", disabled: !ing.lineas.length, onclick: registrarLlegada }, "Registrar llegada"),
      ing.lineas.length ? h("button", { class: "btn sec ancho", style: "margin-top:8px", onclick: async () => { if (await confirmar("Vaciar", "¿Borrar lo escaneado?")) { ing.lineas = []; ing.sid = null; T.repintar(); } } }, "Vaciar lista") : null);
  }

  // ------------------------------------------------------------------ sugerencias de stock (mínimo y «gran venta» con ventas reales)
  async function aceptarSug(codigos, confianza) {
    try { const r = await api("POST", "/inventario/sugerencias/aceptar", { codigos, solo_confianza: confianza || null }); aviso(r.aceptadas.length + " producto(s) actualizados"); }
    catch (e) { aviso(e.message, true); }
    cargar();
  }
  function vistaSugerencias() {
    const s = S(), d = s.sug;
    if (!d) return h("p", { class: "suave" }, "Calculando…");
    const rotulo = { subir: "Subir mínimo", bajar: "Bajar mínimo", igual: "Ya está así", sin_datos: "Sin datos suficientes" };
    const cambios = d.sugerencias.filter((x) => x.estado === "subir" || x.estado === "bajar");
    const lista = h("div", { class: "tarjeta" });
    if (!d.sugerencias.length) lista.append(h("p", { class: "suave" }, "Nada que cambiar por ahora (o aún no hay ventas suficientes)."));
    d.sugerencias.slice(0, 150).forEach((x) => lista.append(h("div", { class: "item", style: "align-items:flex-start", onclick: () => {
      const c = hoja([h("h2", {}, x.descripcion), h("p", { class: "suave" }, x.codigo + " · existencia " + x.existencia), h("p", {}, x.razon || ""),
        (x.estado === "subir" || x.estado === "bajar") ? h("button", { class: "btn ancho", onclick: () => { c.remove(); aceptarSug([x.codigo]); } }, "Aceptar " + x.minimo_sugerido + " / " + x.gran_venta) : null,
        h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => c.remove() }, "Cerrar")]);
    } },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, x.descripcion), h("div", { class: "suave" }, x.codigo + " · mín " + x.minimo_actual + (x.minimo_sugerido != null ? " → " + x.minimo_sugerido + " · gran venta " + x.gran_venta : "") + " · " + x.confianza)),
      h("span", { class: "etiqueta " + (x.estado === "subir" ? "bajo" : "") }, rotulo[x.estado]))));
    return h("div", {},
      h("p", { class: "suave" }, "Calculado con tus ventas reales. No cambia nada hasta que aceptes. Servicio " + Math.round(d.ajustes.servicio * 100) + " %, entrega " + d.ajustes.entrega_dias + " días."),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: s.sugSoloCambios !== false, onchange: (ev) => { s.sugSoloCambios = ev.target.checked; cargar(); } }), " Solo los que cambian"),
      h("div", { class: "sep" }),
      cambios.length ? h("button", { class: "btn ancho", onclick: async () => { if (await confirmar("Aceptar", "Se cambiará el mínimo y la gran venta de los productos con confianza media o alta. ¿Continuar?")) aceptarSug(null, "media"); } }, "Aceptar las de confianza media o alta") : null,
      h("div", { class: "sep" }), lista);
  }

  // ------------------------------------------------------------------ pantalla
  function vista() {
    const s = S();
    const cuerpo = s.tab === "alertas" ? vistaAlertas() : s.tab === "porpedir" ? vistaPorPedir() : s.tab === "pedidos" ? vistaPedidos() : s.tab === "ingreso" ? vistaIngreso()
      : s.tab === "sugerencias" ? vistaSugerencias() : vistaExistencias();
    return h("div", {}, subtabs(TABS, s.tab, (id) => { s.tab = id; cargar(); T.repintar(); }), cuerpo);
  }
  T.registrar({ id: "inventario", titulo: "Inventario", icono: "📦", vista, cargar });
});
