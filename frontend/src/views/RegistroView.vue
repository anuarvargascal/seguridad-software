<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "@/api";

const roles = ref({});
const mensaje = ref("");
const error = ref("");
const cargando = ref(false);
const vistaPrevia = ref("");

const formulario = ref({
  nombre: "",
  email: "",
  password: "",
  fecha_nacimiento: "",
  rol: "",
  codigo_referido: "",
  tarjeta: null,
});

const rolesPublicos = computed(() =>
  Object.entries(roles.value)
    .filter(([, datos]) => datos.registro_publico)
    .map(([clave, datos]) => ({ clave, etiqueta: datos.etiqueta || clave })),
);

const requiereTarjeta = computed(() => formulario.value.rol === "profesional");

onMounted(async () => {
  try {
    const config = await api("/config");
    roles.value = config.roles || {};
    if (rolesPublicos.value.length) formulario.value.rol = rolesPublicos.value[0].clave;
  } catch (e) {
    error.value = e.message;
  }
});

function alCambiarTarjeta(evento) {
  const archivo = evento.target.files?.[0] || null;
  formulario.value.tarjeta = archivo;
  vistaPrevia.value = "";
  if (archivo) {
    vistaPrevia.value = URL.createObjectURL(archivo);
  }
}

function validar() {
  if (!formulario.value.nombre.trim()) return "El nombre es obligatorio.";
  if (!formulario.value.email.includes("@")) return "Debe ingresar un correo válido.";
  if ((formulario.value.password || "").length < 8) return "La contraseña debe tener al menos 8 caracteres.";
  if (!formulario.value.fecha_nacimiento) return "La fecha de nacimiento es obligatoria.";
  if (!formulario.value.rol) return "Debe seleccionar un rol.";
  if (requiereTarjeta.value && !formulario.value.tarjeta) return "La tarjeta profesional es obligatoria para este rol.";
  return "";
}

function limpiar() {
  formulario.value.password = "";
  formulario.value.tarjeta = null;
}

async function registrar() {
  mensaje.value = "";
  error.value = "";

  const fallo = validar();
  if (fallo) {
    error.value = fallo;
    return;
  }

  cargando.value = true;
  try {
    const datos = new FormData();
    datos.append("nombre", formulario.value.nombre.trim());
    datos.append("email", formulario.value.email.trim());
    datos.append("password", formulario.value.password);
    datos.append("fecha_nacimiento", formulario.value.fecha_nacimiento);
    datos.append("rol", formulario.value.rol);
  
    if (formulario.value.codigo_referido.trim()) 
      datos.append("codigo_referido", formulario.value.codigo_referido.trim());
    if (formulario.value.tarjeta) 
      datos.append("tarjeta", formulario.value.tarjeta);

    const respuesta = await api("/auth/registro", { metodo: "POST", cuerpo: datos });
    mensaje.value = `${respuesta.mensaje} Revise su correo para verificar la cuenta.`;
    limpiar();
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}
</script>

<template>
  <div class="row justify-content-center">
    <div class="col-lg-8">
      <div class="card shadow-sm">
        <div class="card-body p-4">
          <h1 class="h4 mb-3">Registro</h1>
          <form @submit.prevent="registrar" novalidate>
            <div class="row g-3">
              <div class="col-md-6">
                <label class="form-label" for="nombre">Nombre completo</label>
                <input id="nombre" v-model="formulario.nombre" class="form-control" required />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="email">Correo</label>
                <input id="email" v-model="formulario.email" type="email" class="form-control" autocomplete="email" required />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="password">Contraseña</label>
                <input id="password" v-model="formulario.password" type="password" class="form-control" autocomplete="new-password" required />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="fecha">Fecha de nacimiento</label>
                <input id="fecha" v-model="formulario.fecha_nacimiento" type="date" class="form-control" required />
              </div>
              <div class="col-md-6">
                <label class="form-label" for="rol">Rol</label>
                <select id="rol" v-model="formulario.rol" class="form-select" required>
                  <option v-for="rol in rolesPublicos" :key="rol.clave" :value="rol.clave">{{ rol.etiqueta }}</option>
                </select>
              </div>
              <div class="col-md-6">
                <label class="form-label" for="codigo">Código de referido (opcional)</label>
                <input id="codigo" v-model="formulario.codigo_referido" class="form-control" maxlength="20" />
              </div>
              <div class="col-12" v-if="requiereTarjeta">
                <label class="form-label" for="tarjeta">Tarjeta profesional (imagen)</label>
                <input id="tarjeta" type="file" class="form-control" accept="image/png,image/jpeg,image/webp" @change="alCambiarTarjeta" />
                <img v-if="vistaPrevia" :src="vistaPrevia" alt="Vista previa de tarjeta" class="img-thumbnail mt-2" style="max-height: 220px;" />
              </div>
            </div>

            <div v-if="mensaje" class="alert alert-success mt-3 py-2">{{ mensaje }}</div>
            <div v-if="error" class="alert alert-danger mt-3 py-2">{{ error }}</div>

            <button type="submit" class="btn btn-dark mt-2" :disabled="cargando">
              {{ cargando ? "Registrando..." : "Crear cuenta" }}
            </button>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
