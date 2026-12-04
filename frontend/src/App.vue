<script setup>
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { sesion } from "@/sesion";
import { api } from "@/api";

const router = useRouter();
const nombreCaso = ref("HealthSync");

const esPaciente = computed(() => sesion.usuario?.rol === "paciente");
const esProfesional = computed(() => sesion.usuario?.rol === "profesional");
const esAdmin = computed(() => sesion.usuario?.rol === "admin");

onMounted(async () => {
  sesion.cargarSiHaceFalta();
  try {
    const config = await api("/config");
    nombreCaso.value = config.nombre || "HealthSync";
  } catch {
    nombreCaso.value = "HealthSync";
  }
});

async function salir() {
  await sesion.salir();
  router.push({ name: "inicio" });
}
</script>

<template>
  <nav class="navbar navbar-expand-lg navbar-dark bg-dark mb-4">
    <div class="container">
      <RouterLink class="navbar-brand" to="/">{{ nombreCaso }}</RouterLink>
      <button
        class="navbar-toggler"
        type="button"
        data-bs-toggle="collapse"
        data-bs-target="#menu-principal"
        aria-controls="menu-principal"
        aria-expanded="false"
        aria-label="Mostrar navegación"
      >
        <span class="navbar-toggler-icon"></span>
      </button>
      <div id="menu-principal" class="collapse navbar-collapse">
        <ul class="navbar-nav me-auto mb-2 mb-lg-0">
          <li class="nav-item"><RouterLink class="nav-link" to="/">Inicio</RouterLink></li>
          <li v-if="esPaciente" class="nav-item"><RouterLink class="nav-link" to="/directorio">Directorio</RouterLink></li>
          <li v-if="sesion.usuario" class="nav-item"><RouterLink class="nav-link" to="/panel">Panel</RouterLink></li>
          <li v-if="sesion.usuario" class="nav-item"><RouterLink class="nav-link" to="/perfil">Perfil</RouterLink></li>
          <li v-if="sesion.usuario" class="nav-item"><RouterLink class="nav-link" to="/consultas">Consultas</RouterLink></li>
          <li v-if="sesion.usuario" class="nav-item"><RouterLink class="nav-link" to="/creditos">Créditos</RouterLink></li>
          <li v-if="esPaciente" class="nav-item"><RouterLink class="nav-link" to="/wearables">Wearables</RouterLink></li>
          <li v-if="esPaciente || esProfesional" class="nav-item"><RouterLink class="nav-link" to="/alertas">Alertas</RouterLink></li>
          <li v-if="esProfesional" class="nav-item"><RouterLink class="nav-link" to="/disponibilidad">Disponibilidad</RouterLink></li>
          <li v-if="esAdmin" class="nav-item"><RouterLink class="nav-link" to="/admin/solicitudes">Admin solicitudes</RouterLink></li>
        </ul>

        <div v-if="sesion.usuario" class="d-flex align-items-center gap-3 text-white small">
          <span>{{ sesion.usuario.nombre }} ({{ sesion.usuario.rol }})</span>
          <button type="button" class="btn btn-outline-light btn-sm" @click="salir">Salir</button>
        </div>
        <div v-else class="d-flex gap-2">
          <RouterLink class="btn btn-outline-light btn-sm" to="/ingresar">Ingresar</RouterLink>
          <RouterLink class="btn btn-light btn-sm" to="/registro">Registrarse</RouterLink>
        </div>
      </div>
    </div>
  </nav>

  <main class="container pb-4">
    <RouterView />
  </main>
</template>
