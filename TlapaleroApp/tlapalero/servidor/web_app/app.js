/* TlapOS — web app para iPhone/Android/cualquier navegador. Habla con la misma API que la app nativa. */
"use strict";
(function () {
  const raiz = document.getElementById("raiz");
  const E = { token: null, yo: null, pestana: "inicio", carrito: [], pago: "efectivo", inv: [], soloAlertas: false,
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
    for (const x of hijos.flat(Infinity)) {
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
  // Formulario sencillo: campos = [{k, etiqueta, tipo?, valor?, opciones?: [[v, texto]]}] → {k: valor} o null si se cancela.
  function formulario(titulo, texto, campos, okTexto) {
    return new Promise((res) => {
      const ctl = {};
      const filas = campos.map((f) => {
        const el = f.opciones
          ? h("select", {}, f.opciones.map(([v, t]) => h("option", { value: v, selected: String(v) === String(f.valor ?? "") }, t)))
          : h("input", { type: f.tipo || "text", value: f.valor ?? "", inputmode: f.tipo === "number" ? "decimal" : undefined, step: f.tipo === "number" ? "any" : undefined });
        ctl[f.k] = el;
        return [h("label", {}, f.etiqueta), el];
      });
      const ok = h("button", { class: "btn", onclick: () => {
        const v = {}; for (const f of campos) v[f.k] = ctl[f.k].value;
        c.remove(); res(v);
      } }, okTexto || "Guardar");
      const no = h("button", { class: "btn sec", onclick: () => { c.remove(); res(null); } }, "Cancelar");
      const c = hoja([h("h2", {}, titulo), texto ? h("p", { class: "suave", style: "white-space:pre-line" }, texto) : null, filas,
                      h("div", { class: "sep" }), h("div", { class: "fila" }, no, h("div", { class: "crece" }), ok)]);
    });
  }
  const num = (t) => { const v = parseFloat(String(t).replace(",", ".")); return Number.isNaN(v) ? null : v; };
  // Descarga con el token (los <a href> no llevan el encabezado Authorization) y abre/guarda el archivo.
  async function bajarBlob(metodo, ruta, cuerpo) {
    const cab = { Authorization: "Bearer " + E.token }; if (cuerpo !== undefined) cab["Content-Type"] = "application/json";
    let r;
    try { r = await fetch(ruta, { method: metodo, headers: cab, body: cuerpo === undefined ? undefined : JSON.stringify(cuerpo) }); }
    catch (e) { throw new ErrorApi(0, "Sin conexión con el servidor"); }
    if (!r.ok) { let d = null; try { d = (await r.json()).detail; } catch (e) { /* sin cuerpo */ } throw new ErrorApi(r.status, typeof d === "string" ? d : "Error " + r.status); }
    return await r.blob();
  }
  function abrirArchivo(blob, nombre) {
    const url = URL.createObjectURL(blob);
    const a = h("a", { href: url, download: nombre, target: "_blank" }); document.body.append(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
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

  // ---------------------------------------------------------------- ayudantes compartidos con las demás pantallas
  const hoyTexto = () => { const d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); };
  function fechaCorta(s) { s = String(s || ""); return s.length >= 16 ? s.slice(8, 10) + "/" + s.slice(5, 7) + "/" + s.slice(0, 4) + " " + s.slice(11, 16) : s; }
  function subtabs(lista, actual, alCambiar) {
    return h("div", { class: "subtabs" }, lista.map(([id, t]) => h("button", { class: id === actual ? "act" : "", onclick: () => alCambiar(id) }, t)));
  }
  // Lee un .csv (separador coma, punto y coma o tabulador; comillas dobles) → lista de objetos con los encabezados de la primera fila.
  function leerCsv(texto) {
    texto = String(texto).replace(/^\uFEFF/, "");
    const primera = texto.split(/\r?\n/)[0] || "";
    const sep = [",", ";", "\t"].map((c) => [c, primera.split(c).length]).sort((a, b) => b[1] - a[1])[0][0];
    const filas = []; let fila = [], campo = "", q = false;
    for (let i = 0; i < texto.length; i++) {
      const c = texto[i];
      if (q) { if (c === '"') { if (texto[i + 1] === '"') { campo += '"'; i++; } else q = false; } else campo += c; }
      else if (c === '"') q = true;
      else if (c === sep) { fila.push(campo); campo = ""; }
      else if (c === "\n" || c === "\r") { if (c === "\r" && texto[i + 1] === "\n") i++; fila.push(campo); campo = ""; if (fila.some((x) => x !== "")) filas.push(fila); fila = []; }
      else campo += c;
    }
    if (campo !== "" || fila.length) { fila.push(campo); if (fila.some((x) => x !== "")) filas.push(fila); }
    if (!filas.length) return [];
    const enc = filas[0].map((x) => x.trim());
    return filas.slice(1).map((f) => Object.fromEntries(enc.map((k, i) => [k, (f[i] ?? "").trim()])));
  }
  function elegirArchivo(accept) {
    return new Promise((res) => {
      const f = h("input", { type: "file", accept: accept || "*/*", style: "display:none", onchange: () => res(f.files[0] || null) });
      document.body.append(f); f.click(); setTimeout(() => f.remove(), 120000);
    });
  }
  function archivoTexto(arch) { return new Promise((ok, mal) => { const r = new FileReader(); r.onload = () => ok(String(r.result)); r.onerror = mal; r.readAsText(arch); }); }
  function archivoBase64(arch) { return new Promise((ok, mal) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = mal; r.readAsDataURL(arch); }); }
  // Lector con la cámara (necesita HTTPS o localhost y un navegador con BarcodeDetector). Con un lector de códigos físico basta escribir en el campo.
  async function camara(titulo, alLeer) {
    if (!("BarcodeDetector" in window) || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) { aviso("Este navegador no lee códigos con la cámara: usa un lector de códigos o escribe el código.", true); return; }
    if (!window.isSecureContext) { aviso("La cámara solo funciona con HTTPS (o desde la misma computadora del servidor). Usa un lector de códigos o escribe el código.", true); return; }
    let flujo;
    try { flujo = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } }); }
    catch (e) { aviso("No se pudo abrir la cámara (¿diste permiso?)", true); return; }
    const video = h("video", { autoplay: true, playsinline: true, muted: true, style: "width:100%;border-radius:10px;background:#000" });
    video.srcObject = flujo;
    let vivo = true;
    const cerrar = () => { vivo = false; flujo.getTracks().forEach((t) => t.stop()); c.remove(); };
    const c = hoja([h("h2", {}, titulo), video, h("p", { class: "suave" }, "Apunta al código de barras. Se cierra con «Listo»."), h("div", { class: "sep" }),
                    h("button", { class: "btn", style: "width:100%", onclick: cerrar }, "Listo")]);
    const det = new BarcodeDetector({ formats: ["ean_13", "ean_8", "code_128", "code_39", "upc_a", "upc_e", "qr_code"] });
    let ultimo = "", cuando = 0;
    const ciclo = async () => {
      while (vivo) {
        try { const r = await det.detect(video); if (r.length) { const v = r[0].rawValue; if (v !== ultimo || Date.now() - cuando > 2500) { ultimo = v; cuando = Date.now(); await alLeer(v); } } } catch (e) { /* cuadro sin código */ }
        await new Promise((ok) => setTimeout(ok, 250));
      }
    };
    ciclo();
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
  const VEN0 = () => ({ cliente: null, ficha: null, domicilio: false, dirId: null, subId: null, estado: "pagado", anticipo: "", promesa: "" });
  E.ven = VEN0();
  function ventaValida() {
    const v = E.ven;
    if (v.domicilio && (!v.cliente || !v.dirId)) return "Para enviar a domicilio elige un cliente y su dirección";
    if ((v.estado === "a_cuenta" || v.estado === "pago_posterior") && (!v.cliente || !v.promesa)) return "Una venta a cuenta o con pago posterior necesita cliente y fecha en que pagará";
    if (v.estado === "a_cuenta" && !(num(v.anticipo) > 0)) return "Escribe el anticipo recibido";
    if (v.estado === "contra_entrega" && !v.domicilio) return "Contra entrega solo aplica con envío a domicilio";
    return "";
  }
  async function vender(permitirSin, confirmarCredito) {
    const v0 = E.ven;
    const cuerpo = { items: E.carrito.map((x) => ({ codigo: x.codigo, cantidad: x.cantidad })), pago: E.pago,
                     permitir_sin_existencia: !!permitirSin, solicitud_id: E.solicitudVenta || (E.solicitudVenta = uuid()),
                     entrega: v0.domicilio ? "domicilio" : "mostrador", estado_pago: v0.estado, anticipo: num(v0.anticipo) || 0, metodo_anticipo: E.pago,
                     confirmar_credito: !!confirmarCredito };
    if (v0.cliente) { cuerpo.cliente_id = v0.cliente.id; cuerpo.cliente = v0.cliente.nombre; }
    if (v0.dirId) cuerpo.direccion_id = Number(v0.dirId);
    if (v0.subId) cuerpo.subrogado_id = Number(v0.subId);
    if (v0.promesa) cuerpo.fecha_promesa = v0.promesa;
    try {
      const r = await api("POST", "/ventas", cuerpo);
      E.carrito = []; E.ultimaCot = null; E.solicitudVenta = null; E.ven = VEN0();
      const v = r.venta;
      const c = hoja([h("h2", {}, "Venta registrada"), h("p", {}, "Folio " + v.folio_texto + " · " + dinero(v.total)),
        v.entrega === "domicilio" ? h("p", {}, "Envío a domicilio") : null,
        v.estado_pago && v.estado_pago !== "pagado" ? h("p", { class: "suave" }, "Pago: " + v.estado_pago.replace("_", " ") + " · pagado " + dinero(v.pagado) + " · saldo " + dinero(v.saldo) + (v.fecha_promesa ? " · promesa " + v.fecha_promesa : "")) : null,
        (r.alertas || []).map((a) => h("p", { class: "suave" }, "⚠ " + a.texto)),
        h("button", { class: "btn", style: "width:100%", onclick: () => c.remove() }, "Listo")]);
    } catch (e) {
      if (e.estado === 400 && /CRÉDITO A REVISIÓN/i.test(e.message) && !confirmarCredito) {
        if (await confirmar("Crédito a revisión", e.message + "\n¿Vender de todos modos?")) return vender(permitirSin, true);
      } else if (e.estado === 400 && /existencia/i.test(e.message) && !permitirSin) {
        if (await confirmar("Falta existencia", e.message + "\n¿Vender de todos modos?")) return vender(true, confirmarCredito);
      } else aviso(e.message, true);
    }
    pintarCuerpo();
  }

  async function elegirCliente() {
    return new Promise((res) => {
      const q = h("input", { type: "search", placeholder: "Nombre o RFC del cliente" });
      const lista = h("div", { class: "tarjeta" });
      const cargar = async () => {
        try {
          const l = await api("GET", "/carteras/clientes?buscar=" + encodeURIComponent(q.value.trim()));
          lista.replaceChildren();
          if (!l.length) lista.append(h("p", { class: "suave" }, "Sin clientes. Dalos de alta en la pestaña Clientes."));
          l.slice(0, 60).forEach((x) => lista.append(h("div", { class: "item", onclick: () => { c.remove(); res(x); } },
            h("div", { class: "crece" }, h("div", { class: "nombre" }, x.nombre), h("div", { class: "suave" }, (x.rfc || "sin RFC") + " · crédito: " + rotCredito(x.credito))))));
        } catch (e) { aviso(e.message, true); }
      };
      q.addEventListener("input", () => { clearTimeout(q._t); q._t = setTimeout(cargar, 250); });
      const c = hoja([h("h2", {}, "Elegir cliente"), q, h("div", { class: "sep" }), lista,
                      h("button", { class: "btn sec", style: "width:100%", onclick: () => { c.remove(); res(null); } }, "Cerrar")]);
      cargar();
    });
  }
  const CREDITOS = [["no_habilitado", "Sin crédito"], ["habilitado", "Crédito habilitado"], ["a_revision", "A revisión"]];
  const rotCredito = (v) => (CREDITOS.find((x) => x[0] === v) || [0, "Sin crédito"])[1];

  function opcionesVenta() {
    const v = E.ven;
    const caja = h("div", {}, h("div", { class: "sep" }), h("h3", {}, "Cliente, entrega y pago"));
    const fila = h("div", { class: "fila" }, h("div", { class: "crece suave" }, v.cliente ? v.cliente.nombre + " · crédito: " + rotCredito(v.cliente.credito) : "Sin cliente (público en general)"),
      h("button", { class: "btn sec", onclick: async () => {
        const x = await elegirCliente(); if (!x) return;
        v.cliente = x; v.dirId = null; v.subId = null; v.ficha = null;
        try { v.ficha = await api("GET", "/carteras/clientes/" + x.id); } catch (e) { aviso(e.message, true); }
        pintarCuerpo();
      } }, v.cliente ? "Cambiar" : "Elegir cliente"),
      v.cliente ? h("button", { class: "btn sec", onclick: () => { E.ven = VEN0(); pintarCuerpo(); } }, "Quitar") : null);
    caja.append(fila);
    caja.append(h("label", { class: "fila" }, h("input", { type: "checkbox", style: "width:auto", checked: v.domicilio, onchange: async (ev) => {
      v.domicilio = ev.target.checked;
      if (v.domicilio && !v.cliente) { const x = await elegirCliente(); if (x) { v.cliente = x; try { v.ficha = await api("GET", "/carteras/clientes/" + x.id); } catch (e) { aviso(e.message, true); } } else v.domicilio = false; }
      if (!v.domicilio) { v.dirId = null; if (v.estado === "contra_entrega") v.estado = "pagado"; }
      pintarCuerpo();
    } }), " Envío a domicilio"));
    if (v.domicilio && v.cliente) {
      const dirs = (v.ficha && v.ficha.direcciones) || [];
      caja.append(dirs.length
        ? h("select", { onchange: (ev) => { v.dirId = ev.target.value; } }, [h("option", { value: "" }, "Elige la dirección…"), dirs.map((d) => h("option", { value: d.id, selected: String(d.id) === String(v.dirId) }, (d.etiqueta ? d.etiqueta + ": " : "") + d.direccion))])
        : h("p", { class: "suave" }, "Este cliente no tiene direcciones: agrégalas en la pestaña Clientes."));
    }
    const subs = (v.ficha && v.ficha.subrogados) || [];
    if (v.cliente && subs.length) caja.append(h("label", {}, "Recoge (opcional)"), h("select", { onchange: (ev) => { v.subId = ev.target.value; } },
      [h("option", { value: "" }, "Él mismo"), subs.map((x) => h("option", { value: x.id, selected: String(x.id) === String(v.subId) }, x.nombre))]));
    const estados = [["pagado", "Pagado ahora"], ...(v.domicilio ? [["contra_entrega", "Contra entrega"]] : []), ["a_cuenta", "Anticipo (a cuenta)"], ["pago_posterior", "Pago posterior"]];
    caja.append(h("label", {}, "Estado del pago"), h("select", { onchange: (ev) => { v.estado = ev.target.value; pintarCuerpo(); } }, estados.map(([k, t]) => h("option", { value: k, selected: k === v.estado }, t))));
    if (v.estado === "a_cuenta") caja.append(h("label", {}, "Anticipo recibido"), h("input", { type: "number", inputmode: "decimal", step: "any", value: v.anticipo, oninput: (ev) => { v.anticipo = ev.target.value; } }));
    if (v.estado === "a_cuenta" || v.estado === "pago_posterior") {
      caja.append(h("label", {}, "Fecha en que pagará"), h("input", { type: "date", value: v.promesa, onchange: (ev) => { v.promesa = ev.target.value; } }));
      if (!v.cliente) caja.append(h("p", { class: "suave" }, "Requiere un cliente con crédito habilitado."));
      else if (v.cliente.credito === "no_habilitado") caja.append(h("p", { class: "suave", style: "color:var(--mal)" }, "Este cliente no tiene crédito habilitado."));
    }
    return caja;
  }

  // Foto del producto (se baja con el token). El root puede subir o cambiar la foto.
  async function verFoto(p) {
    const cont = h("div", {}, h("p", { class: "suave" }, "Cargando foto…"));
    const c = hoja([h("h2", {}, p.nombre || p.descripcion), h("p", { class: "suave" }, p.codigo), cont,
                    h("div", { class: "sep" }), h("button", { class: "btn sec", style: "width:100%", onclick: () => c.remove() }, "Cerrar")]);
    const pintarFoto = async () => {
      cont.replaceChildren();
      let url = null;
      try { url = URL.createObjectURL(await bajarBlob("GET", "/imagenes/producto/" + encodeURIComponent(p.codigo))); }
      catch (e) { cont.append(h("p", { class: "suave" }, e.estado === 404 ? "Este producto aún no tiene foto." : e.message)); }
      if (url) cont.append(h("img", { src: url, style: "width:100%;max-height:50vh;object-fit:contain;border-radius:10px" }));
      if (E.yo.rol === "root") {
        const f = h("input", { type: "file", accept: "image/*", style: "display:none", onchange: async (ev) => {
          const arch = ev.target.files[0]; if (!arch) return;
          try {
            const b64 = await new Promise((ok, mal) => { const r = new FileReader(); r.onload = () => ok(String(r.result).split(",")[1]); r.onerror = mal; r.readAsDataURL(arch); });
            await api("PUT", "/imagenes/subtipo/" + encodeURIComponent(p.codigo.slice(0, 1)) + "/" + encodeURIComponent(p.codigo.slice(1, 3)), { imagen_base64: b64 });
            aviso("Foto guardada en el servidor"); pintarFoto();
          } catch (e) { aviso(e.message, true); }
        } });
        cont.append(h("div", { class: "sep" }), f, h("button", { class: "btn sec", style: "width:100%", onclick: () => f.click() }, "Subir o cambiar foto"),
                    h("p", { class: "suave" }, "La foto sirve para todos los productos del mismo material y subtipo."));
      }
    };
    pintarFoto();
  }

  async function catalogoPdf() {
    const v = await formulario("Catálogo en PDF", "Se genera en el servidor con los precios de hoy. Puede tardar unos minutos.", [
      { k: "formato", etiqueta: "Formato", valor: "lista", opciones: [["lista", "Lista de precios"], ["normal", "Catálogo con fotos"], ["simplificado", "Simplificado"]] },
      { k: "precios", etiqueta: "Mostrar precios", valor: "1", opciones: [["1", "Sí"], ["0", "No"]] }], "Generar");
    if (!v) return;
    aviso("Generando el catálogo…");
    try { abrirArchivo(await bajarBlob("POST", "/catalogo/pdf", { formato: v.formato, mostrar_precios: v.precios === "1" }), "catalogo.pdf"); }
    catch (e) { aviso(e.message, true); }
  }

  function vistaBuscar() {
    const q = h("input", { type: "search", placeholder: "Código, código de barras o nombre", value: E.texto, enterkeyhint: "search",
                           autocapitalize: "none", autocorrect: "off" });
    q.addEventListener("keydown", (ev) => { if (ev.key === "Enter") buscar(q.value); });
    const cont = h("div", {}, h("div", { class: "fila" }, h("div", { class: "crece" }, q),
      h("button", { class: "btn", onclick: () => buscar(q.value) }, "Buscar")),
      h("div", { class: "sep" }), h("div", { class: "fila" },
        h("button", { class: "btn sec", style: "flex:1", onclick: () => camara("Escanear producto", async (t) => { buscar(t); }) }, "📷 Escanear"),
        h("button", { class: "btn sec", style: "flex:1", onclick: catalogoPdf }, "Catálogo PDF")));

    if (E.resultados) {
      const lista = E.resultados.coincidencias || [];
      cont.append(h("div", { class: "sep" }), h("div", { class: "tarjeta" },
        E.resultados.mensaje ? h("p", { class: "suave" }, E.resultados.mensaje) : null,
        lista.length ? lista.map((p) => h("div", { class: "item", onclick: () => { agregar(p); pintarCuerpo(); } },
          h("div", { class: "crece" }, h("div", { class: "nombre" }, p.nombre), h("div", { class: "suave" }, p.codigo + (p.existencia != null ? " · existencia " + p.existencia : ""))),
          h("div", {}, dinero(p.precio)),
          h("button", { class: "btn sec", style: "padding:6px 10px;min-height:36px", title: "Ver foto", onclick: (ev) => { ev.stopPropagation(); verFoto(p); } }, "📷"))) : h("p", {}, "Sin resultados")));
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
      if (E.yo.puede_vender) c.append(opcionesVenta());
      const botones = h("div", { class: "fila" },
        h("button", { class: "btn sec", onclick: async () => { if (await confirmar("Vaciar", "¿Quitar todo de la cotización?")) { E.carrito = []; E.ultimaCot = null; E.ven = VEN0(); pintarCuerpo(); } } }, "Vaciar"),
        h("div", { class: "crece" }),
        h("button", { class: "btn" + (E.yo.puede_vender ? " sec" : ""), onclick: cotizar }, "Calcular"));
      c.append(botones);
      if (E.yo.puede_vender) {
        c.append(h("div", { class: "sep" }), h("button", { class: "btn", style: "width:100%", onclick: async () => {
          const mal = ventaValida(); if (mal) { aviso(mal, true); return; }
          if (await confirmar("Registrar venta", "Se descontará del inventario. ¿Registrar la venta?")) vender(false, false);
        } }, "Registrar venta"));
      } else {
        c.append(h("p", { class: "suave" }, "Estás en la red privada: aquí solo se cotiza y se mueve el inventario. Las ventas se hacen en el local."));
      }
      cont.children[0].after(h("div", { class: "sep" }), c);   // la cotización va arriba de los resultados
    }
    return cont;
  }


  // ---------------------------------------------------------------- secciones y marco
  // Cada pantalla se registra con {id, titulo, icono, grupo, local, root, vista(), cargar?()}.
  //   local: solo desde la red del negocio (por la VPN no se permite)   root: solo el usuario root
  const SEC = {};
  function registrar(d) { SEC[d.id] = d; }
  function visible(d) {
    if (!E.yo) return false;
    if (d.local && E.yo.origen === "remoto") return false;
    if (d.root && E.yo.rol !== "root") return false;
    if (d.vender && !E.yo.puede_vender) return false;
    return true;
  }
  function pintarCuerpo() {
    const m = document.querySelector("main");
    if (!m) return;
    const s = SEC[E.pestana] || SEC.inicio;
    try { m.replaceChildren(s.vista()); } catch (e) { m.replaceChildren(h("div", { class: "tarjeta" }, h("p", {}, "No se pudo mostrar esta pantalla."), h("p", { class: "suave" }, String(e.message || e)))); }
  }
  function irA(p) {
    E.pestana = SEC[p] ? p : "inicio";
    const s = SEC[E.pestana];
    if (s.cargar) s.cargar();
    pintar();
    window.scrollTo(0, 0);
  }

  // Pantalla de inicio: resumen del día, alertas y recordatorios a proveedores
  async function cargarInicio() {
    E.ini = { cargando: true };
    const intentar = async (k, ruta) => { try { E.ini[k] = await api("GET", ruta); } catch (e) { E.ini[k] = null; } };
    await Promise.all([intentar("alertas", "/inventario/alertas"), intentar("recordatorios", "/pedidos/recordatorios"),
      E.yo.origen === "remoto" ? Promise.resolve() : intentar("resumen", "/ventas/resumen?desde=" + hoyTexto() + "&hasta=" + hoyTexto())]);
    E.ini.cargando = false; if (E.pestana === "inicio") pintarCuerpo();
  }
  function vistaInicio() {
    const d = E.ini || { cargando: true };
    const cont = h("div", {});
    const nombre = (E.marca && E.marca.negocio) || "";
    cont.append(h("div", { class: "fila" }, E.logoUrl ? h("img", { src: E.logoUrl, style: "height:44px;max-width:120px;object-fit:contain" }) : null, h("h2", { class: "crece" }, nombre || "Inicio")));
    cont.append(h("p", { class: "suave" }, "Sesión: " + E.yo.usuario + " (" + E.yo.rol + ")"));
    cont.append(h("button", { class: "btn", style: "width:100%;min-height:60px;font-size:17px", onclick: () => { E.inv2 = E.inv2 || {}; E.inv2.tab = "ingreso"; irA("inventario"); } }, "Ingreso de pedidos (llegada de mercancía)"));
    cont.append(h("div", { class: "sep" }), h("div", { class: "fila" },
      h("button", { class: "btn sec", style: "flex:1", onclick: () => irA("vender") }, E.yo.puede_vender ? "Vender" : "Cotizar"),
      h("button", { class: "btn sec", style: "flex:1", onclick: () => { E.inv2 = E.inv2 || {}; E.inv2.tab = "existencias"; irA("inventario"); } }, "Escanear +1"),
      h("button", { class: "btn sec", style: "flex:1", onclick: () => irA(SEC.catalogo && visible(SEC.catalogo) ? "catalogo" : "vender") }, "Buscar")));
    cont.append(h("div", { class: "sep" }));
    if (d.cargando) { cont.append(h("p", { class: "suave" }, "Cargando…")); return cont; }
    if (d.resumen) {
      const r = d.resumen;
      cont.append(h("div", { class: "tarjeta" }, h("h3", {}, "Hoy"),
        dato("Ventas", r.ventas), dato("Total", dinero(r.total)), dato("Descuentos por efectivo", dinero(r.descuentos)), r.canceladas ? dato("Canceladas", r.canceladas) : null,
        Object.entries(r.por_pago || {}).map(([k, v]) => dato(k.replace(/_/g, " "), dinero(v)))));
    }
    const al = d.alertas || [];
    const ta = h("div", { class: "tarjeta" }, h("h3", {}, "Alertas de inventario"));
    if (!al.length) ta.append(h("p", { class: "suave" }, "Sin alertas: todo en nivel."));
    al.slice(0, 6).forEach((a) => ta.append(h("div", { class: "item" }, h("span", { class: "etiqueta " + (a.nivel === "agotado" ? "agotado" : "bajo") }, a.nivel === "agotado" ? "Agotado" : "Por agotarse"),
      h("div", { class: "crece" }, a.codigo + " · " + a.descripcion), h("b", {}, a.existencia))));
    if (al.length > 6) ta.append(h("p", { class: "suave" }, "y " + (al.length - 6) + " más…"));
    if (al.length) ta.append(h("button", { class: "btn sec", onclick: () => { E.inv2 = E.inv2 || {}; E.inv2.tab = "alertas"; irA("inventario"); } }, "Ver todas"));
    cont.append(ta);
    const rc = d.recordatorios || [];
    if (rc.length) {
      const tr = h("div", { class: "tarjeta" }, h("h3", {}, "Recordar a proveedores (faltó material)"));
      rc.forEach((r) => tr.append(h("div", {}, h("b", {}, (r.proveedor || "Proveedor sin nombre") + " · pedido #" + r.orden_id),
        (r.faltantes || []).map((f) => h("div", { class: "suave" }, "• " + f.faltan + " × " + (f.descripcion || f.codigo))),
        h("button", { class: "btn sec", onclick: () => compartirTexto(r.texto, "Recordatorio a " + r.proveedor) }, "Enviar recordatorio"), h("div", { class: "sep" }))));
      cont.append(tr);
    }
    return cont;
  }
  const dato = (k, v) => h("div", { class: "fila", style: "padding:2px 0" }, h("div", { class: "crece suave" }, k), h("div", {}, v));
  async function compartirTexto(texto, titulo) {
    try { if (navigator.share) { await navigator.share({ title: titulo, text: texto }); return; } } catch (e) { if (e.name === "AbortError") return; }
    try { await navigator.clipboard.writeText(texto); aviso("Texto copiado: pégalo en WhatsApp o donde quieras"); }
    catch (e) { hoja([h("h2", {}, titulo), h("textarea", { style: "min-height:140px" }, texto)]); }
  }

  // -- Cuenta: contraseña, tema de la pantalla y salir
  const TEMAS = [["ferreteria", "Ferretería (amarillo)"], ["claro", "Claro"], ["oscuro", "Oscuro"], ["bosque", "Bosque"], ["oceano", "Océano"], ["contraste", "Contraste alto"]];
  function aplicarTema(t) { document.documentElement.dataset.tema = t || "ferreteria"; }
  function vistaCuenta() {
    const a = h("input", { type: "password", placeholder: "Contraseña actual", autocomplete: "current-password" });
    const n = h("input", { type: "password", placeholder: "Contraseña nueva", autocomplete: "new-password" });
    const actual = leer("tlapos_tema") || "ferreteria";
    return h("div", {},
      h("div", { class: "tarjeta" }, h("h3", {}, E.yo.usuario), h("p", { class: "suave" }, "Rol: " + E.yo.rol + " · conexión: " + (E.yo.origen === "remoto" ? "red privada (solo cotizar, inventario y fotos)" : "red del negocio"))),
      h("div", { class: "tarjeta" }, h("h3", {}, "Apariencia (solo en este dispositivo)"),
        h("select", { onchange: (ev) => { guardar("tlapos_tema", ev.target.value); aplicarTema(ev.target.value); } }, TEMAS.map(([k, t]) => h("option", { value: k, selected: k === actual }, t)))),
      h("div", { class: "tarjeta" }, h("h3", {}, "Cambiar contraseña"), a, h("div", { class: "sep" }), n, h("div", { class: "sep" }),
        h("button", { class: "btn", onclick: async () => {
          try { await api("POST", "/sesion/clave", { actual: a.value, nueva: n.value }); aviso("Contraseña cambiada"); a.value = n.value = ""; }
          catch (e) { aviso(e.message, true); }
        } }, "Guardar")),
      h("button", { class: "btn peligro", style: "width:100%", onclick: salir }, "Cerrar sesión"));
  }

  registrar({ id: "inicio", titulo: "Inicio", icono: "🏠", vista: vistaInicio, cargar: cargarInicio });
  registrar({ id: "vender", titulo: "Vender / cotizar", icono: "🔎", vista: vistaBuscar });
  registrar({ id: "cuenta", titulo: "Mi cuenta", icono: "👤", grupo: "Cuenta", vista: vistaCuenta });

  // Nombre y logo del negocio: los define el root en el servidor; aquí solo se ven (el logo se baja con el token y se guarda como blob).
  async function cargarMarca() {
    try {
      const n = await api("GET", "/negocio");
      E.marca = { programa: n.nombre_programa || "TlapOS", negocio: n.nombre || "", version: n.logo_version || "", datos: n };
      if (E.logoVersion === E.marca.version) { pintar(); return; }
      if (E.logoUrl) { URL.revokeObjectURL(E.logoUrl); E.logoUrl = null; }
      E.logoVersion = E.marca.version;
      if (E.marca.version) {
        const r = await fetch("/negocio/logo", { headers: { Authorization: "Bearer " + E.token } });
        if (r.ok) E.logoUrl = URL.createObjectURL(await r.blob());
      }
      pintar();
    } catch (e) { /* sin marca: se queda «TlapOS» */ }
  }

  function menuMas() {
    const grupos = {};
    Object.values(SEC).filter((s) => visible(s) && s.grupo).forEach((s) => (grupos[s.grupo] = grupos[s.grupo] || []).push(s));
    const orden = ["Ventas y clientes", "Productos", "Administración", "Cuenta"];
    const c = hoja([h("h2", {}, "Más opciones"),
      orden.filter((g) => grupos[g]).map((g) => h("div", {}, h("label", {}, g),
        h("div", { class: "rejilla" }, grupos[g].map((s) => h("button", { class: "btn sec", onclick: () => { c.remove(); irA(s.id); } }, s.icono + " " + s.titulo))))),
      h("div", { class: "sep" }), h("button", { class: "btn sec", style: "width:100%", onclick: () => c.remove() }, "Cerrar")]);
  }

  async function pintar() {
    raiz.replaceChildren();
    if (!E.token || !E.yo) { raiz.append(pantallaLogin()); return; }
    if (E.yo.debe_cambiar_clave || E.yo.clave_provisional) { raiz.append(pantallaCambiarClave()); return; }
    if (!SEC[E.pestana] || !visible(SEC[E.pestana])) E.pestana = "inicio";
    const tab = (id, texto) => h("button", { class: E.pestana === id ? "act" : "", onclick: () => irA(id) }, texto);
    const enMas = SEC[E.pestana] && !["inicio", "vender", "inventario"].includes(E.pestana);
    raiz.append(h("header", {}, E.logoUrl ? h("img", { class: "logo", src: E.logoUrl, alt: "Logo del negocio" }) : null, (E.marca && E.marca.programa) || "TlapOS", h("small", {}, E.yo.usuario),
        enMas ? h("small", {}, "· " + SEC[E.pestana].titulo) : null, h("span", { class: "pto" + (E.enLinea ? "" : " off") })),
      E.yo.origen === "remoto" ? h("div", { class: "banner info" }, "Red privada: solo cotizar, inventario y fotos") : null,
      h("main", {}), h("nav", {}, tab("inicio", "🏠 Inicio"), tab("vender", E.yo.puede_vender ? "🛒 Vender" : "🔎 Cotizar"), tab("inventario", "📦 Inventario"),
        h("button", { class: enMas ? "act" : "", onclick: menuMas }, "☰ Más")));
    pintarCuerpo();
    if (E.marca === undefined) { E.marca = null; cargarMarca(); }
  }

  // API para los demás archivos de la web app (se cargan antes y se registran con TLAP_MODULOS)
  const T = { h, api, aviso, hoja, formulario, confirmar, pedirTexto, pedirNumero, conNota, dinero, num, uuid, bajarBlob, abrirArchivo, E, ErrorApi,
              guardar, leer, repintar: pintarCuerpo, registrar, ir: irA, hoy: hoyTexto, fechaCorta, subtabs, leerCsv, elegirArchivo, archivoTexto, archivoBase64,
              camara, elegirCliente, verFoto, catalogoPdf, rotCredito, CREDITOS, dato, compartirTexto, agregarAlCarrito: agregar, cerrarSesion: salir, pintarMarca: () => { E.marca = undefined; pintar(); } };
  (window.TLAP_MODULOS || []).forEach((m) => { try { m(T); } catch (e) { console.error("módulo", e); } });
  aplicarTema(leer("tlapos_tema"));

  (async function iniciar() { await recuperar(); await pintar(); if (E.token && SEC[E.pestana] && SEC[E.pestana].cargar) SEC[E.pestana].cargar(); })();
})();
