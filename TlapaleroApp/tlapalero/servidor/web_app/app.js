/* TlapOS — web app para iPhone/Android/cualquier navegador. Habla con la misma API que la app nativa. */
"use strict";
(function () {
  const raiz = document.getElementById("raiz");
  const E = { token: null, yo: null, pestana: "buscar", carrito: [], pago: "efectivo", inv: [], soloAlertas: false,
              texto: "", resultados: null, enLinea: true, ultimaCot: null };

  // ---------------------------------------------------------------- utilidades
  function h(tag, attrs, ...hijos) {
    const el = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (v === false || v === null || v === undefined) continue;
      if (k === "class") el.className = v;
      else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
      else if (k === "value") el.value = v;
      else el.setAttribute(k, v === true ? "" : v);
    }
    for (const x of hijos.flat()) {
      if (x === null || x === undefined || x === false) continue;
      el.append(x.nodeType ? x : document.createTextNode(String(x)));
    }
    return el;
  }
  const dinero = (n) => "$" + Number(n || 0).toLocaleString("es-MX", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const uuid = () => (crypto.randomUUID ? crypto.randomUUID() : "s" + Date.now() + Math.random().toString(16).slice(2));
  function guardar(k, v) { try { v === null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) { /* modo privado */ } }
  function leer(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }

  function aviso(texto, mal) {
    const t = h("div", { class: "toast" + (mal ? " mal" : "") }, texto);
    document.body.append(t);
    setTimeout(() => t.remove(), mal ? 5000 : 2600);
  }

  class ErrorApi extends Error {
    constructor(estado, mensaje, detalle) { super(mensaje); this.estado = estado; this.detalle = detalle; }
  }

  async function api(metodo, ruta, cuerpo) {
    const cab = { "Content-Type": "application/json" };
    if (E.token) cab["Authorization"] = "Bearer " + E.token;
    let r;
    try {
      r = await fetch(ruta, { method: metodo, headers: cab, body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) });
    } catch (e) {
      E.enLinea = false; pintarEstado();
      throw new ErrorApi(0, "Sin conexión con el servidor. Revisa que estés en la red del negocio (o en la VPN).");
    }
    E.enLinea = true; pintarEstado();
    let datos = null;
    try { datos = await r.json(); } catch (e) { /* sin cuerpo */ }
    if (r.status === 401 && ruta !== "/sesion") { cerrarLocal(); throw new ErrorApi(401, "Tu sesión venció: inicia sesión de nuevo"); }
    if (!r.ok) {
      const d = datos && datos.detail;
      const msg = typeof d === "string" ? d : (d && d.detalle) || (Array.isArray(d) ? "Datos no válidos" : "Error " + r.status);
      throw new ErrorApi(r.status, msg, d);
    }
    return datos;
  }

  // Pide la nota de producto cuando el servidor contesta 409 nota_requerida y repite la operación con ella.
  async function conNota(operacion) {
    try { return await operacion(""); }
    catch (e) {
      if (e.estado === 409 && e.detalle && e.detalle.codigo === "nota_requerida") {
        const prod = (e.detalle.productos || []).map((p) => p.codigo + " " + p.descripcion).join(", ");
        const nota = await pedirTexto("Nota del producto", (e.detalle.detalle || "Este producto necesita una nota") + "\n" + prod,
                                      "Ej.: estante 3, fondo; pedido de Juan…", true);
        if (nota === null) throw new ErrorApi(0, "Cancelado");
        return await operacion(nota);
      }
      throw e;
    }
  }

  // ---------------------------------------------------------------- ventanas
  function hoja(contenido) {
    const c = h("div", { class: "cortina", onclick: (ev) => { if (ev.target === c) c.remove(); } }, h("div", { class: "hoja" }, contenido));
    document.body.append(c);
    return c;
  }
  function pedirTexto(titulo, texto, ayuda, obligatorio) {
    return new Promise((res) => {
      const area = h("textarea", { placeholder: ayuda || "" });
      const ok = h("button", { class: "btn", onclick: () => {
        if (obligatorio && !area.value.trim()) { aviso("Escribe la nota", true); return; }
        c.remove(); res(area.value.trim());
      } }, "Guardar");
      const no = h("button", { class: "btn sec", onclick: () => { c.remove(); res(null); } }, "Cancelar");
      const c = hoja([h("h2", {}, titulo), h("p", { class: "suave", style: "white-space:pre-line" }, texto), area,
                      h("div", { class: "sep" }), h("div", { class: "fila" }, no, h("div", { class: "crece" }), ok)]);
      setTimeout(() => area.focus(), 50);
    });
  }
  function pedirNumero(titulo, texto, inicial) {
    return new Promise((res) => {
      const n = h("input", { type: "number", inputmode: "numeric", value: String(inicial ?? "") });
      const ok = h("button", { class: "btn", onclick: () => {
        const v = parseInt(n.value, 10);
        if (Number.isNaN(v)) { aviso("Escribe un número", true); return; }
        c.remove(); res(v);
      } }, "Aceptar");
      const no = h("button", { class: "btn sec", onclick: () => { c.remove(); res(null); } }, "Cancelar");
      const c = hoja([h("h2", {}, titulo), h("p", { class: "suave" }, texto), n, h("div", { class: "sep" }),
                      h("div", { class: "fila" }, no, h("div", { class: "crece" }), ok)]);
      setTimeout(() => n.focus(), 50);
    });
  }
  function confirmar(titulo, texto, peligro) {
    return new Promise((res) => {
      const ok = h("button", { class: "btn" + (peligro ? " peligro" : ""), onclick: () => { c.remove(); res(true); } }, "Sí");
      const no = h("button", { class: "btn sec", onclick: () => { c.remove(); res(false); } }, "No");
      const c = hoja([h("h2", {}, titulo), h("p", {}, texto), h("div", { class: "fila" }, no, h("div", { class: "crece" }), ok)]);
    });
  }

  // ---------------------------------------------------------------- sesión
  function cerrarLocal() { E.token = null; E.yo = null; E.marca = undefined; E.logoVersion = null; guardar("tlapos_token", null); pintar(); }
  async function salir() {
    try { await api("DELETE", "/sesion"); } catch (e) { /* ya vencida */ }
    E.carrito = []; cerrarLocal();
  }
  async function entrar(usuario, clave) {
    const r = await api("POST", "/sesion", { usuario, clave });
    E.token = r.token; guardar("tlapos_token", r.token); E.yo = r; await pintar();
  }
  async function recuperar() {
    const t = leer("tlapos_token");
    if (!t) return;
    E.token = t;
    try { E.yo = await api("GET", "/yo"); } catch (e) { if (e.estado !== 0) cerrarLocal(); }
  }

  // ---------------------------------------------------------------- pantallas
  function pintarEstado() {
    const p = document.querySelector("header .pto");
    if (p) p.className = "pto" + (E.enLinea ? "" : " off");
  }

  function pantallaLogin() {
    const u = h("input", { autocomplete: "username", autocapitalize: "none", placeholder: "Usuario" });
    const c = h("input", { type: "password", autocomplete: "current-password", placeholder: "Contraseña" });
    const err = h("div", { class: "banner", style: "display:none;border-radius:10px;margin:10px 0" });
    const ir = async () => {
      err.style.display = "none";
      try { await entrar(u.value.trim(), c.value); }
      catch (e) { err.textContent = e.message; err.style.display = "block"; }
    };
    c.addEventListener("keydown", (ev) => { if (ev.key === "Enter") ir(); });
    return h("div", { class: "login" }, h("h1", {}, "TlapOS"), h("p", {}, "Tlapalería"),
      h("label", {}, "Usuario"), u, h("label", {}, "Contraseña"), c, err, h("div", { class: "sep" }),
      h("button", { class: "btn", style: "width:100%", onclick: ir }, "Entrar"));
  }

  function pantallaCambiarClave() {
    const a = h("input", { type: "password", placeholder: "Contraseña actual" });
    const n = h("input", { type: "password", placeholder: "Contraseña nueva" });
    const err = h("div", { class: "banner", style: "display:none;border-radius:10px;margin:10px 0" });
    return h("div", { class: "login" }, h("h1", {}, "Cambia tu contraseña"),
      h("p", {}, E.yo.clave_provisional ? "Tu contraseña es provisional; elige una propia." : "Debes cambiar tu contraseña."),
      a, h("div", { class: "sep" }), n, err, h("div", { class: "sep" }),
      h("button", { class: "btn", style: "width:100%", onclick: async () => {
        try { await api("POST", "/sesion/clave", { actual: a.value, nueva: n.value }); E.yo = await api("GET", "/yo"); aviso("Contraseña cambiada"); pintar(); }
        catch (e) { err.textContent = e.message; err.style.display = "block"; }
      } }, "Guardar"));
  }

  // -- Buscar / cotizar / vender
  async function buscar(texto) {
    E.texto = texto;
    if (!texto.trim()) { E.resultados = null; return pintarCuerpo(); }
    try {
      const r = await api("GET", "/buscar?texto=" + encodeURIComponent(texto.trim()) + "&limite=40");
      E.resultados = r;
      // un código exacto (lector de código de barras) se agrega solo
      if ((r.tipo === "interno" || r.tipo === "externo") && r.coincidencias.length === 1) {
        agregar(r.coincidencias[0]); E.texto = ""; E.resultados = null;
      }
    } catch (e) { aviso(e.message, true); }
    pintarCuerpo();
  }
  function agregar(p) {
    const f = E.carrito.find((x) => x.codigo === p.codigo);
    if (f) f.cantidad += 1; else E.carrito.push({ codigo: p.codigo, nombre: p.nombre || p.descripcion, precio: p.precio, cantidad: 1 });
    E.ultimaCot = null; aviso("Agregado: " + (p.nombre || p.descripcion));
  }
  async function cotizar() {
    if (!E.carrito.length) return;
    try {
      E.ultimaCot = await api("POST", "/cotizaciones/calcular", { items: E.carrito.map((x) => ({ codigo: x.codigo, cantidad: x.cantidad })), pago: E.pago });
    } catch (e) { aviso(e.message, true); E.ultimaCot = null; }
    pintarCuerpo();
  }
  async function vender(permitirSin) {
    const cuerpo = { items: E.carrito.map((x) => ({ codigo: x.codigo, cantidad: x.cantidad })), pago: E.pago,
                     permitir_sin_existencia: !!permitirSin, solicitud_id: E.solicitudVenta || (E.solicitudVenta = uuid()) };
    try {
      const r = await api("POST", "/ventas", cuerpo);
      E.carrito = []; E.ultimaCot = null; E.solicitudVenta = null;
      const v = r.venta;
      const c = hoja([h("h2", {}, "Venta registrada"), h("p", {}, "Folio " + v.folio_texto + " · " + dinero(v.total)),
        (r.alertas || []).map((a) => h("p", { class: "suave" }, "⚠ " + a.texto)),
        h("button", { class: "btn", style: "width:100%", onclick: () => c.remove() }, "Listo")]);
    } catch (e) {
      if (e.estado === 400 && /existencia/i.test(e.message) && !permitirSin) {
        if (await confirmar("Falta existencia", e.message + "\n¿Vender de todos modos?")) return vender(true);
      } else aviso(e.message, true);
    }
    pintarCuerpo();
  }

  function vistaBuscar() {
    const q = h("input", { type: "search", placeholder: "Código, código de barras o nombre", value: E.texto, enterkeyhint: "search",
                           autocapitalize: "none", autocorrect: "off" });
    q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") buscar(q.value); });
    const cont = h("div", {}, h("div", { class: "fila" }, h("div", { class: "crece" }, q),
      h("button", { class: "btn", onclick: () => buscar(q.value) }, "Buscar")));

    if (E.resultados) {
      const lista = E.resultados.coincidencias || [];
      cont.append(h("div", { class: "sep" }), h("div", { class: "tarjeta" },
        E.resultados.mensaje ? h("p", { class: "suave" }, E.resultados.mensaje) : null,
        lista.length ? lista.map((p) => h("div", { class: "item", onclick: () => { agregar(p); pintarCuerpo(); } },
          h("div", { class: "crece" }, h("div", { class: "nombre" }, p.nombre), h("div", { class: "suave" }, p.codigo + (p.existencia != null ? " · existencia " + p.existencia : ""))),
          h("div", {}, dinero(p.precio)))) : h("p", {}, "Sin resultados")));
    }
    if (E.carrito.length) {
      const c = h("div", { class: "tarjeta" }, h("h3", {}, "Cotización"));
      E.carrito.forEach((x) => c.append(h("div", { class: "item" },
        h("div", { class: "crece" }, h("div", { class: "nombre" }, x.nombre), h("div", { class: "suave" }, x.codigo + " · " + dinero(x.precio))),
        h("div", { class: "cant" },
          h("button", { onclick: () => { x.cantidad -= 1; if (x.cantidad <= 0) E.carrito = E.carrito.filter((y) => y !== x); E.ultimaCot = null; pintarCuerpo(); } }, "−"),
          h("span", {}, x.cantidad),
          h("button", { onclick: () => { x.cantidad += 1; E.ultimaCot = null; pintarCuerpo(); } }, "+")))));
      const pago = h("select", { onchange: (ev) => { E.pago = ev.target.value; E.ultimaCot = null; pintarCuerpo(); } },
        [["efectivo", "Efectivo"], ["tarjeta", "Tarjeta de crédito"], ["tarjeta_debito", "Tarjeta de débito"], ["transferencia", "Transferencia"], ["otro", "Otro"]]
          .map(([v, t]) => h("option", { value: v, selected: v === E.pago }, t)));
      c.append(h("label", {}, "Forma de pago"), pago, h("div", { class: "sep" }));
      if (E.ultimaCot) {
        const t = E.ultimaCot;
        c.append(h("div", { class: "fila" }, h("div", { class: "crece suave" }, "Subtotal " + dinero(t.bruto) + (t.descuento ? " · descuento " + dinero(t.descuento) : "")),
          h("div", { class: "total" }, dinero(t.total))));
        (t.sin_precio || []).forEach((s) => c.append(h("p", { class: "suave" }, "Sin precio: " + (s.codigo || s))));
        (t.sin_existencia || []).forEach((s) => c.append(h("p", { class: "suave" }, "⚠ Sin existencia suficiente: " + (s.codigo || s))));
      }
      const botones = h("div", { class: "fila" },
        h("button", { class: "btn sec", onclick: async () => { if (await confirmar("Vaciar", "¿Quitar todo de la cotización?")) { E.carrito = []; E.ultimaCot = null; pintarCuerpo(); } } }, "Vaciar"),
        h("div", { class: "crece" }),
        h("button", { class: "btn" + (E.yo.puede_vender ? " sec" : ""), onclick: cotizar }, "Calcular"));
      c.append(botones);
      if (E.yo.puede_vender) {
        c.append(h("div", { class: "sep" }), h("button", { class: "btn", style: "width:100%", onclick: async () => {
          if (await confirmar("Registrar venta", "Se descontará del inventario. ¿Registrar la venta?")) vender(false);
        } }, "Registrar venta"));
      } else {
        c.append(h("p", { class: "suave" }, "Estás en la red privada: aquí solo se cotiza y se mueve el inventario. Las ventas se hacen en el local."));
      }
      cont.children[0].after(h("div", { class: "sep" }), c);   // la cotización va arriba de los resultados
    }
    return cont;
  }

  // -- Inventario
  async function cargarInventario() {
    try { E.inv = await api("GET", "/inventario" + (E.soloAlertas ? "?solo_alertas=true" : "")); }
    catch (e) { aviso(e.message, true); }
    pintarCuerpo();
  }
  function vistaInventario() {
    const filtro = h("input", { type: "search", placeholder: "Filtrar por código o nombre", value: E.filtroInv || "" });
    filtro.addEventListener("input", () => { E.filtroInv = filtro.value; pintarLista(); });
    const lista = h("div", { class: "tarjeta", id: "lista-inv" });
    function pintarLista() {
      const f = (E.filtroInv || "").toLowerCase();
      lista.replaceChildren();
      const filas = E.inv.filter((x) => !f || x.codigo.toLowerCase().includes(f) || (x.descripcion || "").toLowerCase().includes(f));
      if (!filas.length) lista.append(h("p", { class: "suave" }, "Sin productos"));
      filas.slice(0, 200).forEach((x) => lista.append(h("div", { class: "item", onclick: () => detalle(x) },
        h("div", { class: "crece" }, h("div", { class: "nombre" }, x.descripcion), h("div", { class: "suave" }, x.codigo + (x.nota ? " · 📝 " + x.nota : ""))),
        h("div", { style: "text-align:right" }, h("div", { class: "nombre" }, x.existencia), h("span", { class: "etiqueta " + (x.nivel || "") }, x.nivel || "")))));
    }
    pintarLista();
    return h("div", {}, filtro, h("div", { class: "sep" }),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: E.soloAlertas, onchange: (ev) => { E.soloAlertas = ev.target.checked; cargarInventario(); } }), " Solo lo que se está agotando"),
      h("div", { class: "sep" }), lista);
  }
  function detalle(x) {
    const c = hoja([h("h2", {}, x.descripcion), h("p", { class: "suave" }, x.codigo + " · existencia " + x.existencia + " · mínimo " + x.minimo),
      x.nota ? h("div", { class: "tarjeta" }, "📝 " + x.nota) : null,
      h("div", { class: "fila" },
        h("button", { class: "btn", style: "flex:1", onclick: () => { c.remove(); mover(x, +1); } }, "＋ Entrada"),
        h("button", { class: "btn sec", style: "flex:1", onclick: () => { c.remove(); mover(x, -1); } }, "－ Salida")),
      h("div", { class: "sep" }),
      h("div", { class: "fila" },
        h("button", { class: "btn sec", style: "flex:1", onclick: () => { c.remove(); contar(x); } }, "Contar"),
        h("button", { class: "btn sec", style: "flex:1", onclick: () => { c.remove(); editarNota(x); } }, "Nota")),
      h("div", { class: "sep" }), h("button", { class: "btn sec", style: "width:100%", onclick: () => c.remove() }, "Cerrar")]);
  }
  async function mover(x, signo) {
    const n = await pedirNumero(signo > 0 ? "Entrada" : "Salida", x.descripcion + "\n¿Cuántas piezas?", 1);
    if (n === null || n <= 0) return;
    const sid = uuid();
    try {
      const r = await conNota((nota) => api("POST", "/inventario/" + encodeURIComponent(x.codigo) + "/ajuste",
        { delta: signo * n, motivo: signo > 0 ? "entrada (web)" : "salida (web)", solicitud_id: sid, nota }));
      aviso("Existencia: " + r.existencia + (r.alerta ? " ⚠ " + r.alerta.texto : ""));
    } catch (e) { if (e.message !== "Cancelado") aviso(e.message, true); }
    cargarInventario();
  }
  async function contar(x) {
    const n = await pedirNumero("Conteo", x.descripcion + "\nExistencia real contada:", x.existencia);
    if (n === null || n < 0) return;
    try {
      const r = await conNota((nota) => api("PUT", "/inventario/" + encodeURIComponent(x.codigo), { existencia: n, motivo: "conteo (web)", nota }));
      aviso("Existencia: " + r.existencia);
    } catch (e) { if (e.message !== "Cancelado") aviso(e.message, true); }
    cargarInventario();
  }
  async function editarNota(x) {
    const n = await pedirTexto("Nota del producto", x.descripcion, x.nota || "Ej.: estante 3, fondo");
    if (n === null) return;
    try { await api("PUT", "/inventario/" + encodeURIComponent(x.codigo) + "/nota", { nota: n }); aviso("Nota guardada"); }
    catch (e) { aviso(e.message, true); }
    cargarInventario();
  }

  // -- Sugerencias de stock
  async function cargarSugerencias() {
    try { E.sug = await api("GET", "/inventario/sugerencias?solo_cambios=" + (E.sugSoloCambios !== false)); }
    catch (e) { aviso(e.message, true); }
    pintarCuerpo();
  }
  async function aceptarSug(codigos, confianza) {
    try {
      const r = await api("POST", "/inventario/sugerencias/aceptar", { codigos, solo_confianza: confianza || null });
      aviso(r.aceptadas.length + " producto(s) actualizados");
    } catch (e) { aviso(e.message, true); }
    cargarSugerencias();
  }
  function vistaSugerencias() {
    const d = E.sug;
    if (!d) return h("p", { class: "suave" }, "Calculando…");
    const rotulo = { subir: "Subir mínimo", bajar: "Bajar mínimo", igual: "Ya está así", sin_datos: "Sin datos suficientes" };
    const cambios = d.sugerencias.filter((x) => x.estado === "subir" || x.estado === "bajar");
    const lista = h("div", { class: "tarjeta" });
    if (!d.sugerencias.length) lista.append(h("p", { class: "suave" }, "Nada que cambiar por ahora (o aún no hay ventas suficientes)."));
    d.sugerencias.slice(0, 150).forEach((x) => lista.append(h("div", { class: "item", style: "align-items:flex-start", onclick: () => {
      const c = hoja([h("h2", {}, x.descripcion), h("p", { class: "suave" }, x.codigo + " · existencia " + x.existencia),
        h("p", {}, x.razon || ""),
        (x.estado === "subir" || x.estado === "bajar") ? h("button", { class: "btn", style: "width:100%", onclick: () => { c.remove(); aceptarSug([x.codigo]); } }, "Aceptar " + x.minimo_sugerido + " / " + x.gran_venta) : null,
        h("div", { class: "sep" }), h("button", { class: "btn sec", style: "width:100%", onclick: () => c.remove() }, "Cerrar")]);
    } },
      h("div", { class: "crece" }, h("div", { class: "nombre" }, x.descripcion),
        h("div", { class: "suave" }, x.codigo + " · mín " + x.minimo_actual + (x.minimo_sugerido != null ? " → " + x.minimo_sugerido + " · gran venta " + x.gran_venta : "") + " · " + x.confianza)),
      h("span", { class: "etiqueta " + (x.estado === "subir" ? "bajo" : "") }, rotulo[x.estado]))));
    return h("div", {},
      h("p", { class: "suave" }, "Calculado con tus ventas reales. No cambia nada hasta que aceptes. Servicio " + Math.round(d.ajustes.servicio * 100) + " %."),
      h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: E.sugSoloCambios !== false, onchange: (ev) => { E.sugSoloCambios = ev.target.checked; cargarSugerencias(); } }), " Solo los que cambian"),
      h("div", { class: "sep" }),
      cambios.length ? h("button", { class: "btn", style: "width:100%", onclick: async () => {
        if (await confirmar("Aceptar", "Se cambiará el mínimo y la gran venta de los productos con confianza media o alta. ¿Continuar?")) aceptarSug(null, "media");
      } }, "Aceptar las de confianza media o alta") : null,
      h("div", { class: "sep" }), lista);
  }

  // -- Cuenta
  function vistaCuenta() {
    const a = h("input", { type: "password", placeholder: "Contraseña actual" });
    const n = h("input", { type: "password", placeholder: "Contraseña nueva" });
    return h("div", {},
      h("div", { class: "tarjeta" }, h("h3", {}, E.yo.usuario), h("p", { class: "suave" }, "Rol: " + E.yo.rol + " · conexión: " + (E.yo.origen === "remoto" ? "red privada (solo cotizar e inventario)" : "red del negocio"))),
      h("div", { class: "tarjeta" }, h("h3", {}, "Cambiar contraseña"), a, h("div", { class: "sep" }), n, h("div", { class: "sep" }),
        h("button", { class: "btn", onclick: async () => {
          try { await api("POST", "/sesion/clave", { actual: a.value, nueva: n.value }); aviso("Contraseña cambiada"); a.value = n.value = ""; }
          catch (e) { aviso(e.message, true); }
        } }, "Guardar")),
      h("button", { class: "btn peligro", style: "width:100%", onclick: salir }, "Cerrar sesión"));
  }

  // ---------------------------------------------------------------- marco
  function pintarCuerpo() {
    const m = document.querySelector("main");
    if (!m) return;
    m.replaceChildren(E.pestana === "buscar" ? vistaBuscar() : E.pestana === "inventario" ? vistaInventario() : E.pestana === "stock" ? vistaSugerencias() : vistaCuenta());
  }
  function irA(p) { E.pestana = p; if (p === "inventario") cargarInventario(); if (p === "stock") cargarSugerencias(); pintar(); }

  // Nombre y logo del negocio: los define el root en el servidor; aquí solo se ven (el logo se baja con el token y se guarda como blob).
  async function cargarMarca() {
    try {
      const n = await api("GET", "/negocio");
      E.marca = { programa: n.nombre_programa || "TlapOS", negocio: n.nombre || "", version: n.logo_version || "" };
      if (E.logoVersion === E.marca.version) return;
      if (E.logoUrl) { URL.revokeObjectURL(E.logoUrl); E.logoUrl = null; }
      E.logoVersion = E.marca.version;
      if (E.marca.version) {
        const r = await fetch("/negocio/logo", { headers: { Authorization: "Bearer " + E.token } });
        if (r.ok) E.logoUrl = URL.createObjectURL(await r.blob());
      }
      pintar();
    } catch (e) { /* sin marca: se queda «TlapOS» */ }
  }

  async function pintar() {
    raiz.replaceChildren();
    if (!E.token || !E.yo) { raiz.append(pantallaLogin()); return; }
    if (E.yo.debe_cambiar_clave || E.yo.clave_provisional) { raiz.append(pantallaCambiarClave()); return; }
    const tab = (id, texto) => h("button", { class: E.pestana === id ? "act" : "", onclick: () => irA(id) }, texto);
    raiz.append(h("header", {}, E.logoUrl ? h("img", { class: "logo", src: E.logoUrl, alt: "Logo del negocio" }) : null, (E.marca && E.marca.programa) || "TlapOS", h("small", {}, E.yo.usuario), h("span", { class: "pto" + (E.enLinea ? "" : " off") })),
      E.yo.origen === "remoto" ? h("div", { class: "banner info" }, "Red privada: solo cotizar y mover inventario") : null,
      h("main", {}), h("nav", {}, tab("buscar", "🔎 Buscar"), tab("inventario", "📦 Inventario"), tab("stock", "📈 Stock"), tab("cuenta", "👤 Cuenta")));
    pintarCuerpo();
    if (E.marca === undefined) { E.marca = null; cargarMarca(); }
  }

  (async function iniciar() { await recuperar(); await pintar(); if (E.token && E.pestana === "inventario") cargarInventario(); })();
})();
