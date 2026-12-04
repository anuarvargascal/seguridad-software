<script setup>
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api";

const route = useRoute();
const estado = ref("verificando");
const mensaje = ref("");
const error = ref("");
const email = ref("");

async function verificar(token) {
  try {
    mensaje.value = (await api("/auth/verificar-correo", { metodo: "POST", cuerpo: { token } })).mensaje;
    estado.value = "ok";
  } catch (e) {
    error.value = e.message;
    estado.value = "error";
  }
}

async function reenviar() {
  mensaje.value = "";
  error.value = "";
  if (!email.value.includes("@")) return (error.value = "Debe ingresar un correo válido.");
  try {
    mensaje.value = (await api("/auth/reenviar-verificacion", { metodo: "POST", cuerpo: { email: email.value.trim() } })).mensaje;
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(() => {
  const token = String(route.query.token || "").trim();
  if (token) {
    void verificar(token);
  } else {
    estado.value = "sin-token";
  }
});
</script>

<template>
  <div class="row justify-content-center">
    <div class="col-lg-6">
      <div class="card shadow-sm"><div class="card-body p-4">
        <h1 class="h4 mb-3">Verificación de correo</h1>

        <div v-if="estado === 'verificando'" class="text-secondary">Verificando el enlace...</div>
        <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
        <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

        <div v-if="estado === 'sin-token' || estado === 'error'">
          <p class="text-secondary">Si el enlace venció o no lo recibió, solicite uno nuevo.</p>
          <form class="row g-2" @submit.prevent="reenviar">
            <div class="col-8"><label class="visually-hidden" for="verificacion-email">Correo de la cuenta</label><input id="verificacion-email" class="form-control" type="email" placeholder="Correo de la cuenta" v-model="email" required /></div>
            <div class="col-4"><button type="submit" class="btn btn-dark w-100">Reenviar</button></div>
          </form>
        </div>
      </div></div>
    </div>
  </div>
</template>
