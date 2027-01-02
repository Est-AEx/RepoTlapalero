/* TlapOS web · Ventas: historial (ticket, nota, cancelar, cobros) y Pagos pendientes (clientes y proveedores). Solo desde la red del negocio. */
"use strict";
(window.TLAP_MODULOS = window.TLAP_MODULOS || []).push(function (T) {
  const { h, api, aviso, hoja, formulario, confirmar, dinero, num, uuid, E, fechaCorta, subtabs, bajarBlob, abrirArchivo, compartirTexto, dato } = T;
  const METODOS = [["efectivo", "Efectivo"], ["tarjeta", "Tarjeta"], ["transferencia", "Transferencia"], ["otro", "Otro"]];
  const ESTADOS_PAGO = { pagado: "Pagado", contra_entrega: "Contra entrega", a_cuenta: "A cuenta", pago_posterior: "Pago posterior" };
  const anchoTicket = () => (E.marca && E.marca.datos && E.marca.datos.ticket_ancho) || 80;

  // ------------------------------------------------------------------ historial de ventas
  const V = () => (E.vt = E.vt || { desde: T.hoy(), hasta: T.hoy(), tipo: "", canceladas: true });
  async function cargarVentas() {
    const v = V();
    const q = "desde=" + encodeURIComponent(v.desde || "") + "&hasta=" + encodeURIComponent(v.hasta || "") + (v.tipo ? "&tipo=" + v.tipo : "") + "&canceladas=" + v.canceladas + "&limite=300";
    try {
      [v.lista, v.resumen] = await Promise.all([api("GET", "/ventas?" + q), api("GET", "/ventas/resumen?desde=" + encodeURIComponent(v.desde || "") + "&hasta=" + encodeURIComponent(v.hasta || "") + (v.tipo ? "&tipo=" + v.tipo : ""))]);
    } catch (e) { aviso(e.message, true); v.lista = v.lista || []; }
    if (E.pestana === "ventas") T.repintar();
  }
  function vistaVentas() {
    const v = V();
    const fil = h("div", { class: "tarjeta" },
      h("div", { class: "fila" }, h("div", { class: "crece" }, h("label", {}, "Desde"), h("input", { type: "date", value: v.desde, onchange: (ev) => { v.desde = ev.target.value; cargarVentas(); } })),
        h("div", { class: "crece" }, h("label", {}, "Hasta"), h("input", { type: "date", value: v.hasta, onchange: (ev) => { v.hasta = ev.target.value; cargarVentas(); } }))),
      h("div", { class: "fila", style: "margin-top:6px" },
        h("select", { onchange: (ev) => { v.tipo = ev.target.value; cargarVentas(); } }, [["", "Todas"], ["publico", "Público en general"], ["factura", "Con factura"]].map(([k, t]) => h("option", { value: k, selected: k === v.tipo }, t))),
        h("label", { class: "fila", style: "margin:0;white-space:nowrap" }, h("input", { type: "checkbox", style: "width:auto", checked: v.canceladas, onchange: (ev) => { v.canceladas = ev.target.checked; cargarVentas(); } }), " Canceladas")));
    const cont = h("div", {}, fil);
    const r = v.resumen;
    if (r) cont.append(h("div", { class: "tarjeta" }, dato("Ventas", r.ventas), dato("Total", dinero(r.total)), dato("Ticket promedio", dinero(r.ticket_promedio)), dato("Descuentos por efectivo", dinero(r.descuentos)),
      r.canceladas ? dato("Canceladas", r.canceladas) : null, Object.entries(r.por_pago || {}).map(([k, x]) => dato(k.replace(/_/g, " "), dinero(x))),
      (r.mas_vendidos || []).length ? h("div", {}, h("label", {}, "Más vendidos"), r.mas_vendidos.slice(0, 5).map((m) => h("div", { class: "suave" }, m.piezas + " × " + (m.descripcion || m.codigo) + " · " + dinero(m.importe)))) : null));
    const lista = h("div", { class: "tarjeta" });
    if (!v.lista) lista.append(h("p", { class: "suave" }, "Cargando…"));
    else if (!v.lista.length) lista.append(h("p", { class: "suave" }, "Sin ventas en ese periodo."));
    (v.lista || []).forEach((x) => lista.append(h("div", { class: "item", onclick: () => detalleVenta(x.folio) },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, (x.folio_texto || "Folio " + x.folio) + (x.cliente ? " · " + x.cliente : "")),
        h("div", { class: "suave" }, fechaCorta(x.fecha) + " · " + x.pago.replace(/_/g, " ") + (x.tipo === "factura" ? " · factura" : "") + (x.entrega === "domicilio" ? " · domicilio" : ""))),
      h("div", { style: "text-align:right" }, h("div", { class: "nombre" }, dinero(x.total)),
        x.estado !== "activa" ? h("span", { class: "etiqueta agotado" }, "cancelada") : x.estado_pago && x.estado_pago !== "pagado" ? h("span", { class: "etiqueta bajo" }, ESTADOS_PAGO[x.estado_pago] || x.estado_pago) : null))));
    cont.append(lista);
    return cont;
  }
  async function detalleVenta(folio) {
    let x;
    try { x = await api("GET", "/ventas/" + folio); } catch (e) { aviso(e.message, true); return; }
    const c = hoja(h("div", {}));
    const cuerpo = c.querySelector(".hoja");
    const recargar = () => { c.remove(); detalleVenta(folio); cargarVentas(); if (E.pestana === "pagos") cargarPagos(); };
    const pagos = x.pagos || [];
    cuerpo.replaceChildren(
      h("h2", {}, (x.folio_texto || "Folio " + x.folio) + (x.estado !== "activa" ? " · CANCELADA" : "")),
      h("p", { class: "suave" }, fechaCorta(x.fecha) + " · " + x.pago.replace(/_/g, " ") + (x.cliente ? " · " + x.cliente : "") + (x.tipo === "factura" ? " · pide factura" : "") + (x.atendio ? " · le atendió " + x.atendio : "")),
      h("table", { class: "tabla" }, h("tr", {}, h("th", {}, "Artículo"), h("th", { class: "num" }, "Cant."), h("th", { class: "num" }, "Importe")),
        (x.items || []).map((i) => h("tr", {}, h("td", {}, i.descripcion || i.codigo, h("div", { class: "nota-linea" }, i.codigo + " · " + dinero(i.precio) + " c/u")), h("td", { class: "num" }, i.cantidad), h("td", { class: "num" }, dinero(i.subtotal))))),
      h("div", { class: "fila", style: "margin-top:8px" }, h("div", { class: "crece suave" }, x.descuento ? "Incluye descuento por efectivo de " + dinero(x.descuento) : ""), h("div", { class: "total" }, dinero(x.total))),
      x.entrega === "domicilio" ? h("p", {}, "🚚 Envío a domicilio" + (x.subrogado ? " · recoge " + x.subrogado : "")) : null,
      x.estado_pago && x.estado_pago !== "pagado" ? h("p", { style: "color:var(--aviso)" }, (ESTADOS_PAGO[x.estado_pago] || x.estado_pago) + " · pagado " + dinero(x.pagado) + " · saldo " + dinero(x.saldo) + (x.fecha_promesa ? " · promete " + x.fecha_promesa : "")) : null,
      pagos.length ? h("div", { class: "tarjeta" }, h("h3", {}, "Cobros"), pagos.map((p) => h("div", { class: "fila" }, h("div", { class: "crece suave" }, fechaCorta(p.fecha) + " · " + p.metodo + (p.nota ? " · " + p.nota : "")), h("b", {}, dinero(p.monto)),
        E.yo.rol === "root" && !p.anulado ? h("button", { class: "btn sec mini", onclick: async () => { const m = await T.pedirTexto("Anular cobro", "Se anula el cobro de " + dinero(p.monto) + ". Escribe el motivo.", "Motivo", true); if (m === null) return; try { await api("DELETE", "/pagos/" + p.id + "?motivo=" + encodeURIComponent(m)); aviso("Cobro anulado"); recargar(); } catch (e) { aviso(e.message, true); } } }, "Anular") : null))) : null,
      (x.advertencias || []).map((a) => h("p", { class: "suave" }, "⚠ " + a)),
      h("div", { class: "sep" }),
      h("div", { class: "fila" },
        h("button", { class: "btn sec", style: "flex:1", onclick: async () => { try { abrirArchivo(await bajarBlob("GET", "/ventas/" + folio + "/ticket?formato=pdf&ancho=" + anchoTicket()), "ticket-" + folio + ".pdf"); } catch (e) { aviso(e.message, true); } } }, "Ticket PDF"),
        h("button", { class: "btn sec", style: "flex:1", onclick: async () => { try { const t = await (await bajarBlob("GET", "/ventas/" + folio + "/ticket?formato=txt&ancho=" + anchoTicket())).text(); const k = hoja([h("h2", {}, "Ticket " + folio), h("div", { class: "pre" }, t), h("div", { class: "sep" }), h("div", { class: "fila" }, h("button", { class: "btn sec", style: "flex:1", onclick: () => compartirTexto(t, "Ticket " + folio) }, "Compartir / copiar"), h("button", { class: "btn", style: "flex:1", onclick: () => k.remove() }, "Cerrar"))]); } catch (e) { aviso(e.message, true); } } }, "Ticket texto")),
      h("div", { class: "sep" }),
      h("button", { class: "btn sec ancho", onclick: async () => { try { abrirArchivo(await bajarBlob("GET", "/ventas/" + folio + "/nota.pdf"), "nota-" + folio + ".pdf"); } catch (e) { aviso(e.message, true); } } }, "Nota de venta (PDF)"),
      x.estado === "activa" && x.saldo > 0 ? h("div", {}, h("div", { class: "sep" }), h("div", { class: "fila" },
        h("button", { class: "btn", style: "flex:1", onclick: () => { c.remove(); cobrar({ folio: x.folio, folio_texto: x.folio_texto, saldo: x.saldo }); } }, "Registrar cobro"),
        h("button", { class: "btn sec", style: "flex:1", onclick: async () => {
          const v = await formulario("Corregir pendiente", "", [{ k: "fecha", etiqueta: "Fecha en que pagará", tipo: "date", valor: x.fecha_promesa || "" },
            { k: "estado", etiqueta: "Estado del pago", opciones: Object.entries(ESTADOS_PAGO), valor: x.estado_pago }]);
          if (!v) return;
          try { await api("PUT", "/ventas/" + folio + "/pendiente", { fecha_promesa: v.fecha || null, estado_pago: v.estado }); aviso("Guardado"); recargar(); } catch (e) { aviso(e.message, true); }
        } }, "Corregir"))) : null,
      x.estado === "activa" ? h("div", {}, h("div", { class: "sep" }), h("button", { class: "btn peligro ancho", onclick: () => cancelar(x, c) }, "Cancelar esta venta")) : null,
      h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => c.remove() }, "Cerrar"));
  }
  async function cancelar(x, hojaAbierta) {
    const motivo = await T.pedirTexto("Cancelar venta " + (x.folio_texto || x.folio), "Se regresan las piezas al inventario y queda anotado quién canceló y por qué.", "Motivo", true);
    if (motivo === null) return;
    const intentar = async (forzar) => {
      try { await api("POST", "/ventas/" + x.folio + "/cancelar", { motivo, forzar }); aviso("Venta cancelada"); hojaAbierta.remove(); cargarVentas(); }
      catch (e) {
        if (!forzar && E.yo.rol === "root" && /export/i.test(e.message)) { if (await confirmar("Venta ya exportada", e.message + "\n¿Cancelarla de todos modos? (queda registrado)", true)) return intentar(true); }
        else aviso(e.message, true);
      }
    };
    intentar(false);
  }

  // ------------------------------------------------------------------ pagos pendientes
  async function cargarPagos() {
    try { E.pagos = await api("GET", "/pagos/pendientes"); } catch (e) { aviso(e.message, true); E.pagos = { clientes: { registros: [], total: 0, vencido: 0 }, proveedores: { registros: [], total: 0, sin_costo: 0 } }; }
    if (E.pestana === "pagos") T.repintar();
  }
  async function cobrar(r) {
    const v = await formulario("Cobrar " + (r.folio_texto || r.folio), "Saldo " + dinero(r.saldo), [
      { k: "monto", etiqueta: "Monto", tipo: "number", valor: String(r.saldo) }, { k: "metodo", etiqueta: "Forma de pago", opciones: METODOS, valor: "efectivo" }, { k: "nota", etiqueta: "Nota (opcional)" }], "Registrar pago");
    if (!v) return;
    if (!(num(v.monto) > 0)) { aviso("Escribe un monto mayor a cero", true); return; }
    try { await api("POST", "/ventas/" + r.folio + "/pagos", { monto: num(v.monto), metodo: v.metodo, nota: v.nota, solicitud_id: uuid() }); aviso("Pago registrado"); }
    catch (e) { aviso(e.message, true); }
    cargarPagos(); cargarVentas();
  }
  async function costoPedido(r) {
    const v = await formulario("Costo del pedido " + r.orden_id, "", [{ k: "costo", etiqueta: "Costo total", tipo: "number", valor: r.costo_total ?? "" }, { k: "fecha", etiqueta: "Fecha aproximada de pago", tipo: "date", valor: r.fecha_pago_aprox || "" }]);
    if (!v) return;
    if (num(v.costo) === null || num(v.costo) < 0) { aviso("Escribe el costo", true); return; }
    try { await api("PUT", "/pedidos/" + r.orden_id + "/costo", { costo_total: num(v.costo), fecha_pago_aprox: v.fecha || null }); aviso("Costo guardado"); } catch (e) { aviso(e.message, true); }
    cargarPagos();
  }
  async function pagarPedido(r) {
    const v = await formulario("Pagar pedido " + r.orden_id, "Saldo " + dinero(r.saldo) + " · costo " + dinero(r.costo_total), [
      { k: "monto", etiqueta: "Monto", tipo: "number", valor: String(r.saldo) }, { k: "metodo", etiqueta: "Forma de pago", opciones: METODOS, valor: "efectivo" }, { k: "nota", etiqueta: "Nota (opcional)" }], "Registrar pago");
    if (!v) return;
    if (!(num(v.monto) > 0)) { aviso("Escribe un monto mayor a cero", true); return; }
    try { await api("POST", "/pedidos/" + r.orden_id + "/pagos", { monto: num(v.monto), metodo: v.metodo, nota: v.nota, solicitud_id: uuid() }); aviso("Pago registrado"); } catch (e) { aviso(e.message, true); }
    cargarPagos();
  }
  function vistaPagos() {
    const d = E.pagos;
    if (!d) return h("p", { class: "suave" }, "Cargando…");
    const vista = E.pagosVista || "clientes";
    const cont = h("div", {}, subtabs([["clientes", "Nos deben"], ["proveedores", "Debemos"]], vista, (k) => { E.pagosVista = k; T.repintar(); }));
    if (vista === "clientes") {
      const c = d.clientes;
      cont.append(h("div", { class: "tarjeta" }, h("div", { class: "fila" }, h("div", { class: "crece" }, "Total por cobrar"), h("div", { class: "total" }, dinero(c.total))), h("div", { class: "suave" }, "Vencido: " + dinero(c.vencido))));
      const l = h("div", { class: "tarjeta" });
      if (!c.registros.length) l.append(h("p", { class: "suave" }, "Nadie te debe nada."));
      c.registros.forEach((r) => l.append(h("div", { class: "item", onclick: () => detalleVenta(r.folio) },
        h("div", { class: "crece" }, h("div", { class: "nombre" }, (r.folio_texto || "Folio " + r.folio) + " · " + (r.cliente || "sin cliente")),
          h("div", { class: "suave" }, "Total " + dinero(r.total) + " · pagado " + dinero(r.pagado) + (r.fecha_promesa ? " · promete " + r.fecha_promesa : "") + (r.entrega === "domicilio" ? " · domicilio" : ""))),
        h("div", { style: "text-align:right" }, h("div", { class: "nombre" }, dinero(r.saldo)), r.vencido ? h("span", { class: "etiqueta agotado" }, "vencido") : null,
          h("div", {}, h("button", { class: "btn mini", onclick: (ev) => { ev.stopPropagation(); cobrar(r); } }, "Cobrar"))))));
      cont.append(l);
    } else {
      const p = d.proveedores;
      cont.append(h("div", { class: "tarjeta" }, h("div", { class: "fila" }, h("div", { class: "crece" }, "Total por pagar"), h("div", { class: "total" }, dinero(p.total))),
        p.sin_costo ? h("div", { class: "suave", style: "color:var(--mal)" }, p.sin_costo + " pedido(s) recibidos sin costo capturado") : null));
      const l = h("div", { class: "tarjeta" });
      if (!p.registros.length) l.append(h("p", { class: "suave" }, "No hay pedidos pendientes de pago."));
      p.registros.forEach((r) => l.append(h("div", { class: "item", onclick: () => (r.costo_total == null ? costoPedido(r) : pagarPedido(r)) },
        h("div", { class: "crece" }, h("div", { class: "nombre" }, "Pedido " + r.orden_id + " · " + (r.proveedor || "proveedor")),
          h("div", { class: "suave" }, "Recibido " + r.recibido + "/" + r.pedido + (r.costo_total == null ? " · toca para capturar el costo" : " · costo " + dinero(r.costo_total) + " · pagado " + dinero(r.pagado)) + (r.fecha_pago_aprox ? " · pago aprox. " + r.fecha_pago_aprox : ""))),
        h("div", { style: "text-align:right" }, r.saldo != null ? h("div", { class: "nombre" }, dinero(r.saldo)) : null, r.vencido ? h("span", { class: "etiqueta agotado" }, "vencido") : null,
          r.costo_total != null ? h("div", {}, h("button", { class: "btn sec mini", onclick: (ev) => { ev.stopPropagation(); costoPedido(r); } }, "Costo")) : null))));
      cont.append(l);
    }
    return cont;
  }

  T.registrar({ id: "ventas", titulo: "Ventas", icono: "🧾", grupo: "Ventas y clientes", local: true, vista: vistaVentas, cargar: cargarVentas });
  T.registrar({ id: "pagos", titulo: "Pagos pendientes", icono: "💳", grupo: "Ventas y clientes", local: true, vista: vistaPagos, cargar: cargarPagos });
});
