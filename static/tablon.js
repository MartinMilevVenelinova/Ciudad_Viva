"use strict";

// Los diálogos nativos gestionan el foco, el teclado y el cierre con Escape.
document.addEventListener("click", (evento) => {
  const boton = evento.target.closest("button");
  if (!boton) return;
  if (boton.hasAttribute("data-abrir")) document.getElementById(boton.dataset.abrir).showModal();
  if (boton.hasAttribute("data-cerrar")) boton.closest("dialog").close();
  if (boton.hasAttribute("data-quitar")) boton.closest(".aviso").remove();
  if (boton.hasAttribute("data-ampliar")) {
    const modal = document.querySelector("#ampliacion");
    const foto = boton.querySelector("img");
    modal.querySelector("img").src = foto.src;
    modal.querySelector("img").alt = foto.alt;
    modal.showModal();
  }
});
document.querySelectorAll("dialog").forEach((dialogo) => {
  dialogo.addEventListener("click", (evento) => {
    if (evento.target !== dialogo) return;
    const rect = dialogo.getBoundingClientRect();
    if (evento.clientX < rect.left || evento.clientX > rect.right ||
        evento.clientY < rect.top || evento.clientY > rect.bottom) dialogo.close();
  });
});

// Archivos locales. Una URL de objeto permite reproducir sin subir previamente.
const zona = document.querySelector(".subida");
if (zona) {
  const entrada = zona.querySelector('input[type="file"]');
  const error = document.querySelector(".error-js");
  const previas = document.querySelector(".previas");
  const extensiones = entrada.accept.split(",");
  let seleccion = [];
  let urls = [];

  function dibujar() {
    urls.forEach((url) => URL.revokeObjectURL(url));
    urls = [];
    previas.replaceChildren();
    const lista = new DataTransfer();
    seleccion.forEach((archivo, indice) => {
      lista.items.add(archivo);
      const tarjeta = document.createElement("div");
      tarjeta.className = "previa";
      const ext = archivo.name.split(".").pop().toLowerCase();
      let etiqueta;
      if (["jpg", "jpeg", "gif", "webp", "png"].includes(ext)) etiqueta = "img";
      else if (["mp4", "webm", "mov"].includes(ext)) etiqueta = "video";
      else if (["mp3", "wav", "ogg", "m4a"].includes(ext)) etiqueta = "audio";
      if (etiqueta) {
        const medio = document.createElement(etiqueta);
        medio.src = URL.createObjectURL(archivo);
        urls.push(medio.src);
        if (etiqueta === "img") medio.alt = archivo.name;
        else {
          medio.controls = true;
          medio.preload = "metadata";
          medio.setAttribute("aria-label", archivo.name);
        }
        tarjeta.append(medio);
      }
      const nombre = document.createElement("span");
      nombre.textContent = archivo.name;
      const peso = document.createElement("small");
      peso.textContent = ext.toUpperCase() + " · " + (archivo.size < 1048576 ?
        Math.ceil(archivo.size / 1024) + " KB" : (archivo.size / 1048576).toFixed(1) + " MB");
      nombre.append(peso);
      const quitar = document.createElement("button");
      quitar.type = "button";
      quitar.textContent = "×";
      quitar.setAttribute("aria-label", "Quitar " + archivo.name);
      quitar.addEventListener("click", () => { seleccion.splice(indice, 1); dibujar(); });
      tarjeta.append(nombre, quitar);
      previas.append(tarjeta);
    });
    // El servidor recibirá exactamente los archivos que aún figuran en pantalla.
    entrada.files = lista.files;
  }

  function incorporar(nuevos) {
    const errores = [];
    for (const archivo of nuevos) {
      const ext = "." + archivo.name.split(".").pop().toLowerCase();
      if (!extensiones.includes(ext)) errores.push(archivo.name + " tiene un formato no permitido.");
      else if (archivo.size > 15 * 1024 * 1024) errores.push(archivo.name + " supera los 15 MB.");
      else if (!archivo.size) errores.push(archivo.name + " está vacío.");
      else seleccion.push(archivo);
    }
    error.textContent = errores.join(" ");
    dibujar();
  }

  entrada.addEventListener("change", () => incorporar([...entrada.files]));
  zona.addEventListener("dragover", (evento) => {
    evento.preventDefault();
    zona.classList.add("arrastrando");
  });
  zona.addEventListener("dragleave", () => zona.classList.remove("arrastrando"));
  zona.addEventListener("drop", (evento) => {
    evento.preventDefault();
    zona.classList.remove("arrastrando");
    incorporar([...evento.dataTransfer.files]);
  });
}
document.querySelectorAll("[data-publicar]").forEach((form) => {
  const boton = form.querySelector('button[type="submit"]');
  const original = boton.innerHTML;
  form.addEventListener("submit", () => {
    boton.disabled = true;
    boton.textContent = "Enviando…";
  });
  window.addEventListener("pageshow", (evento) => {
    if (!evento.persisted) return;
    boton.disabled = false;
    boton.innerHTML = original;
  });
});
