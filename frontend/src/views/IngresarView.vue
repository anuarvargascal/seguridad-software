<script setup>
import { ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api";
import { sesion } from "@/sesion";

const router = useRouter();
const route = useRoute();

const email = ref("");
const password = ref("");
const error = ref("");
const cargando = ref(false);

function validar() {
  if (!email.value.includes("@")) return "Debe ingresar un correo válido.";
  if (!password.value) return "La contraseña es obligatoria.";
  return "";
}

async function ingresar() {
  error.value = "";
  const fallo = validar();
  if (fallo) {
    error.value = fallo;
    return;
  }

  cargando.value = true;
  try {
    const datos = await api("/auth/ingresar", {
      metodo: "POST",
      cuerpo: { email: email.value.trim(), password: password.value },
    });
    sesion.iniciar(datos.usuario);
    await sesion.refrescar();
    router.push(route.query.redirigir ? String(route.query.redirigir) : { name: "panel" });
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}
</script>

<template>
  <div class="row justify-content-center">
    <div class="col-md-6 col-lg-5">
      <div class="card shadow-sm">
        <div class="card-body p-4">
          <h1 class="h4 mb-3">Ingresar</h1>
          <form @submit.prevent="ingresar" novalidate>
            <div class="mb-3">
              <label class="form-label" for="email">Correo</label>
              <input id="email" v-model="email" type="email" class="form-control" autocomplete="username" required />
            </div>
            <div class="mb-3">
              <label class="form-label" for="password">Contraseña</label>
              <input id="password" v-model="password" type="password" class="form-control" autocomplete="current-password" required />
            </div>
            <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
            <button type="submit" class="btn btn-dark w-100" :disabled="cargando">
              {{ cargando ? "Ingresando..." : "Ingresar" }}
            </button>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>
