/* TlapOS web · Clientes y proveedores (alta, edición, crédito, direcciones con mapa, subrogados), usuarios y auditoría. Solo desde la red del negocio. */
"use strict";
(window.TLAP_MODULOS = window.TLAP_MODULOS || []).push(function (T) {
  const { h, api, aviso, hoja, formulario, confirmar, num, E, subtabs, fechaCorta, rotCredito, CREDITOS } = T;

  // ------------------------------------------------------------------ carteras
  const K = (nombre) => ((E.cart = E.cart || {})[nombre] = E.cart[nombre] || { filtro: "", inactivos: false });
  async function cargarCartera(nombre) {
    const k = K(nombre);
    try { k.lista = await api("GET", "/carteras/" + nombre + "?buscar=" + encodeURIComponent(k.filtro || "") + (k.inactivos ? "&inactivos=true" : "")); } catch (e) { aviso(e.message, true); k.lista = []; }
    if (E.pestana === nombre) T.repintar();
  }
  function vistaCartera(nombre) {
    const k = K(nombre), singular = nombre === "clientes" ? "cliente" : "proveedor";
    const q = h("input", { type: "search", placeholder: "Buscar " + singular + " por nombre o RFC", value: k.filtro || "" });
    q.addEventListener("input", () => { k.filtro = q.value; clearTimeout(q._t); q._t = setTimeout(() => cargarCartera(nombre), 300); });
    const lista = h("div", { class: "tarjeta" });
    if (!k.lista) lista.append(h("p", { class: "suave" }, "Cargando…"));
    else if (!k.lista.length) lista.append(h("p", { class: "suave" }, "Sin " + nombre + "."));
    (k.lista || []).slice(0, 200).forEach((x) => lista.append(h("div", { class: "item", onclick: () => ficha(nombre, x.id) },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, x.nombre + (x.activo === 0 ? " (inactivo)" : "")), h("div", { class: "suave" }, [x.rfc, x.telefono].filter(Boolean).join(" · ") || "sin RFC ni teléfono")),
      nombre === "clientes" ? h("span", { class: "etiqueta " + (x.credito === "habilitado" ? "ok" : x.credito === "a_revision" ? "bajo" : "") }, rotCredito(x.credito)) : null)));
    return h("div", {}, h("div", { class: "fila" }, h("div", { class: "crece" }, q), h("button", { class: "btn", onclick: () => formularioContacto(nombre, null) }, "＋ Nuevo")),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: k.inactivos, onchange: (ev) => { k.inactivos = ev.target.checked; cargarCartera(nombre); } }), " Ver también los inactivos"),
      h("div", { class: "sep" }), lista);
  }
  async function formularioContacto(nombre, x) {
    let cat = { regimenes: [], usos_cfdi: [] };
    if (nombre === "clientes") { try { cat = await api("GET", "/sat/catalogos"); } catch (e) { /* sin catálogos: se escribe la clave */ } }
    const campos = [{ k: "nombre", etiqueta: "Nombre", valor: x?.nombre }, { k: "rfc", etiqueta: "RFC", valor: x?.rfc }, { k: "razon_social", etiqueta: "Razón social (como en la constancia fiscal)", valor: x?.razon_social },
      { k: "cp_fiscal", etiqueta: "C.P. fiscal", valor: x?.cp_fiscal }, { k: "email", etiqueta: "Correo", tipo: "email", valor: x?.email }, { k: "telefono", etiqueta: "Teléfono", tipo: "tel", valor: x?.telefono },
      { k: "direccion", etiqueta: "Dirección", valor: x?.direccion }, { k: "notas", etiqueta: "Notas", valor: x?.notas }];
    if (nombre === "clientes") campos.splice(3, 0,
      { k: "regimen_fiscal", etiqueta: "Régimen fiscal", valor: x?.regimen_fiscal || "", opciones: [["", "—"], ...cat.regimenes.map((r) => [r.clave, r.clave + " " + r.nombre])] },
      { k: "uso_cfdi", etiqueta: "Uso de CFDI", valor: x?.uso_cfdi || "", opciones: [["", "—"], ...cat.usos_cfdi.map((r) => [r.clave, r.clave + " " + r.nombre])] });
    const v = await formulario(x ? "Editar" : nombre === "clientes" ? "Nuevo cliente" : "Nuevo proveedor", "", campos);
    if (!v) return null;
    if (!v.nombre.trim()) { aviso("Escribe el nombre", true); return null; }
    try {
      const cuerpo = Object.fromEntries(Object.entries(v).map(([k, val]) => [k, String(val).trim()]));
      if (x) await api("PUT", "/carteras/" + nombre + "/" + x.id, cuerpo); else await api("POST", "/carteras/" + nombre, cuerpo);
      aviso("Guardado"); cargarCartera(nombre); return true;
    } catch (e) { aviso(e.message, true); return null; }
  }
  async function ficha(nombre, id) {
    let x;
    try { x = await api("GET", "/carteras/" + nombre + "/" + id); } catch (e) { aviso(e.message, true); return; }
    const c = hoja(h("div", {}));
    const cuerpo = c.querySelector(".hoja");
    const repintar = () => { c.remove(); ficha(nombre, id); cargarCartera(nombre); };
    const datos = [["RFC", x.rfc], ["Razón social", x.razon_social], ["Régimen fiscal", x.regimen_fiscal], ["Uso CFDI", x.uso_cfdi], ["C.P. fiscal", x.cp_fiscal], ["Correo", x.email], ["Teléfono", x.telefono], ["Dirección", x.direccion], ["Notas", x.notas]].filter((p) => p[1]);
    const bloques = [h("h2", {}, x.nombre + (x.activo === 0 ? " (inactivo)" : "")), h("div", { class: "tarjeta" }, datos.length ? datos.map(([k, v]) => T.dato(k, v)) : h("p", { class: "suave" }, "Sin datos de contacto"))];
    if (nombre === "clientes") {
      bloques.push((x.falta_para_factura || []).length ? h("div", { class: "tarjeta" }, h("span", { class: "etiqueta bajo" }, "Faltan datos para facturar"), h("p", {}, x.falta_para_factura.join(", "))) : h("p", {}, h("span", { class: "etiqueta ok" }, "Datos completos para facturar")));
      // crédito
      const sel = h("select", { onchange: async (ev) => { try { await api("PUT", "/clientes/" + id + "/credito", { estado: ev.target.value, nota: x.credito_nota || "" }); aviso("Crédito actualizado"); cargarCartera("clientes"); } catch (e) { aviso(e.message, true); } } },
        CREDITOS.map(([k, t]) => h("option", { value: k, selected: k === x.credito }, t)));
      bloques.push(h("div", { class: "tarjeta" }, h("h3", {}, "Crédito"), sel, x.credito_nota ? h("p", { class: "suave" }, x.credito_nota) : null,
        h("button", { class: "btn sec mini", style: "margin-top:6px", onclick: async () => { const n = await T.pedirTexto("Nota del crédito", x.nombre, x.credito_nota || "Ej.: límite 5,000; paga los viernes"); if (n === null) return; try { await api("PUT", "/clientes/" + id + "/credito", { estado: x.credito, nota: n }); aviso("Nota guardada"); repintar(); } catch (e) { aviso(e.message, true); } } }, "Editar nota"),
        h("p", { class: "suave" }, "«A revisión» con pagos pendientes pide confirmación al vender a crédito; «Sin crédito» no permite ventas a cuenta ni con pago posterior.")));
      // direcciones
      const dirs = h("div", { class: "tarjeta" }, h("h3", {}, "Direcciones de entrega (" + x.direcciones.length + "/3)"), x.direcciones.length ? null : h("p", { class: "suave" }, "Sin direcciones."));
      x.direcciones.forEach((d) => dirs.append(h("div", { class: "item", style: "align-items:flex-start" },
        h("div", { class: "crece" }, h("div", { class: "nombre" }, d.etiqueta || "Dirección"), h("div", {}, d.direccion), d.referencia ? h("div", { class: "suave" }, "Ref.: " + d.referencia) : null,
          h("a", { href: d.mapa || "https://www.google.com/maps/search/?api=1&query=" + encodeURIComponent(d.direccion), target: "_blank", rel: "noopener" }, "📍 Ver en el mapa")),
        h("button", { class: "btn sec mini", onclick: async () => { if (await confirmar("Quitar dirección", "¿Quitar esta dirección?")) { try { await api("DELETE", "/direcciones/" + d.id); repintar(); } catch (e) { aviso(e.message, true); } } } }, "Quitar"))));
      if (x.direcciones.length < 3) dirs.append(h("button", { class: "btn sec ancho", onclick: async () => {
        const v = await formulario("Nueva dirección", "Las coordenadas son opcionales (en Google Maps, mantén presionado el punto y copia los números).", [
          { k: "etiqueta", etiqueta: "Etiqueta (Casa, Obra…)" }, { k: "direccion", etiqueta: "Dirección" }, { k: "referencia", etiqueta: "Referencia (opcional)" }, { k: "lat", etiqueta: "Latitud (opcional)", tipo: "number" }, { k: "lng", etiqueta: "Longitud (opcional)", tipo: "number" }]);
        if (!v) return;
        if (!v.direccion.trim()) { aviso("Escribe la dirección", true); return; }
        try { await api("POST", "/clientes/" + id + "/direcciones", { direccion: v.direccion.trim(), etiqueta: v.etiqueta.trim(), referencia: v.referencia.trim(), lat: num(v.lat), lng: num(v.lng) }); repintar(); } catch (e) { aviso(e.message, true); }
      } }, "Agregar dirección"));
      bloques.push(dirs);
      // subrogados
      const subs = h("div", { class: "tarjeta" }, h("h3", {}, "Personas autorizadas (subrogados)"), x.subrogados.length ? null : h("p", { class: "suave" }, "Ninguna."));
      x.subrogados.forEach((s) => subs.append(h("div", { class: "item" }, h("div", { class: "crece" }, h("div", { class: "nombre" }, s.nombre), h("div", { class: "suave" }, [s.telefono, s.notas].filter(Boolean).join(" · "))),
        h("button", { class: "btn sec mini", onclick: async () => { try { await api("DELETE", "/subrogados/" + s.id); repintar(); } catch (e) { aviso(e.message, true); } } }, "Quitar"))));
      subs.append(h("button", { class: "btn sec ancho", onclick: async () => {
        const v = await formulario("Nueva persona autorizada", "", [{ k: "nombre", etiqueta: "Nombre" }, { k: "telefono", etiqueta: "Teléfono", tipo: "tel" }, { k: "notas", etiqueta: "Notas (opcional)" }]);
        if (!v) return;
        if (!v.nombre.trim()) { aviso("Escribe el nombre", true); return; }
        try { await api("POST", "/clientes/" + id + "/subrogados", { nombre: v.nombre.trim(), telefono: v.telefono.trim(), notas: v.notas.trim() }); repintar(); } catch (e) { aviso(e.message, true); }
      } }, "Agregar persona"));
      bloques.push(subs);
    }
    bloques.push(h("div", { class: "fila" },
      h("button", { class: "btn", style: "flex:1", onclick: async () => { c.remove(); if (await formularioContacto(nombre, x)) ficha(nombre, id); } }, "Editar"),
      x.telefono ? h("a", { class: "btn sec", style: "flex:1;text-align:center;text-decoration:none;display:flex;align-items:center;justify-content:center;color:inherit", href: "tel:" + x.telefono }, "Llamar") : null,
      h("button", { class: "btn sec", style: "flex:1", onclick: async () => { try { await api("PUT", "/carteras/" + nombre + "/" + id + "/activo", { activo: x.activo === 0 }); aviso(x.activo === 0 ? "Reactivado" : "Desactivado"); repintar(); } catch (e) { aviso(e.message, true); } } }, x.activo === 0 ? "Reactivar" : "Desactivar")),
      h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: () => c.remove() }, "Cerrar"));
    cuerpo.replaceChildren(...bloques);
  }

  // ------------------------------------------------------------------ usuarios y auditoría (solo root)
  const U = () => (E.usr = E.usr || { tab: "usuarios", f: { usuario: "", accion: "", texto: "", desde: "" } });
  async function cargarUsuarios() {
    const u = U();
    try {
      if (u.tab === "usuarios") u.lista = await api("GET", "/usuarios");
      else { const f = u.f; u.audit = await api("GET", "/auditoria?usuario=" + encodeURIComponent(f.usuario) + "&accion=" + encodeURIComponent(f.accion) + "&texto=" + encodeURIComponent(f.texto) + "&desde=" + encodeURIComponent(f.desde) + "&limite=300"); }
    } catch (e) { aviso(e.message, true); }
    if (E.pestana === "usuarios") T.repintar();
  }
  function vistaUsuarios() {
    const u = U();
    const cont = h("div", {}, subtabs([["usuarios", "Usuarios"], ["auditoria", "Auditoría"]], u.tab, (t) => { u.tab = t; cargarUsuarios(); T.repintar(); }));
    if (u.tab === "auditoria") return vistaAuditoria(cont, u);
    cont.append(h("button", { class: "btn ancho", onclick: async () => {
      const v = await formulario("Nuevo usuario", "Tendrá que cambiar la contraseña al entrar. Usa una contraseña temporal larga.", [{ k: "usuario", etiqueta: "Usuario" }, { k: "clave", etiqueta: "Contraseña temporal", tipo: "password" }], "Crear usuario");
      if (!v) return;
      try { await api("POST", "/usuarios", { usuario: v.usuario.trim(), clave: v.clave }); aviso("Usuario creado"); cargarUsuarios(); } catch (e) { aviso(e.message, true); }
    } }, "＋ Nuevo usuario"), h("div", { class: "sep" }));
    const l = h("div", { class: "tarjeta" });
    if (!u.lista) l.append(h("p", { class: "suave" }, "Cargando…"));
    (u.lista || []).forEach((x) => l.append(h("div", { class: "item", style: "align-items:flex-start" },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, x.usuario + (x.rol === "root" ? " (root)" : "")), h("div", { class: "suave" }, (x.activo ? "activo" : "desactivado") + (x.ultimo_acceso ? " · último acceso " + fechaCorta(x.ultimo_acceso) : " · nunca ha entrado") + (x.clave_provisional ? " · contraseña provisional" : ""))),
      h("div", { style: "display:flex;flex-direction:column;gap:4px" },
        h("button", { class: "btn sec mini", onclick: async () => {
          const v = await formulario("Nueva contraseña de " + x.usuario, x.rol === "root" ? "" : "Tendrá que cambiarla al entrar.", [{ k: "n", etiqueta: "Contraseña nueva", tipo: "password" }], "Cambiar");
          if (!v) return;
          try { await api("PUT", "/usuarios/" + x.id + "/clave", { nueva: v.n }); aviso("Contraseña cambiada"); cargarUsuarios(); } catch (e) { aviso(e.message, true); }
        } }, "Contraseña"),
        x.rol === "root" ? null : h("button", { class: "btn sec mini", onclick: async () => { try { await api("PUT", "/usuarios/" + x.id + "/activo", { activo: !x.activo }); cargarUsuarios(); } catch (e) { aviso(e.message, true); } } }, x.activo ? "Desactivar" : "Reactivar")))));
    cont.append(l);
    return cont;
  }
  function vistaAuditoria(cont, u) {
    const f = u.f, d = u.audit;
    const ctl = (k, ph, tipo) => h("input", { type: tipo || "text", placeholder: ph, value: f[k], onchange: (ev) => { f[k] = ev.target.value; cargarUsuarios(); } });
    cont.append(h("div", { class: "tarjeta" },
      h("select", { onchange: (ev) => { f.usuario = ev.target.value; cargarUsuarios(); } }, [["", "Todos los usuarios"], ...((d && d.usuarios) || []).map((x) => [x, x])].map(([k, t]) => h("option", { value: k, selected: k === f.usuario }, t))),
      h("div", { class: "sep" }), ctl("accion", "Acción (ej. auth.login_fallido, ventas)"), h("div", { class: "sep" }), ctl("texto", "Texto en el detalle"), h("label", {}, "Desde"), ctl("desde", "", "date"),
      h("div", { class: "sep" }), h("button", { class: "btn sec ancho", onclick: async () => { try { const r = await api("GET", "/auditoria/verificar"); aviso(r.integra ? "Cadena íntegra (" + r.registros + " registros)" : "⚠ ALTERADA desde el registro " + r.primer_registro_alterado, !r.integra); } catch (e) { aviso(e.message, true); } } }, "Verificar integridad de la cadena")));
    const l = h("div", { class: "tarjeta" });
    if (!d) l.append(h("p", { class: "suave" }, "Cargando…"));
    else if (!d.registros.length) l.append(h("p", { class: "suave" }, "Sin registros con ese filtro."));
    (d ? d.registros : []).forEach((r) => l.append(h("div", { class: "item", style: "align-items:flex-start;" + (/fallido|bloqueado|cancel|anul|forz/.test(r.accion) ? "background:#fff0d6;margin:0 -6px;padding:10px 6px" : "") },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, r.accion), h("div", { class: "suave" }, fechaCorta(r.fecha_utc) + " UTC · " + (r.usuario || "(sin sesión)") + (r.entidad ? " · " + r.entidad + (r.entidad_id ? " " + r.entidad_id : "") : "")), r.detalle ? h("div", { class: "nota-linea" }, r.detalle) : null))));
    cont.append(l);
    return cont;
  }

  T.registrar({ id: "clientes", titulo: "Clientes", icono: "👥", grupo: "Ventas y clientes", local: true, vista: () => vistaCartera("clientes"), cargar: () => cargarCartera("clientes") });
  T.registrar({ id: "proveedores", titulo: "Proveedores", icono: "🚚", grupo: "Ventas y clientes", local: true, vista: () => vistaCartera("proveedores"), cargar: () => cargarCartera("proveedores") });
  T.registrar({ id: "usuarios", titulo: "Usuarios y auditoría", icono: "🔐", grupo: "Administración", local: true, root: true, vista: vistaUsuarios, cargar: cargarUsuarios });
});
