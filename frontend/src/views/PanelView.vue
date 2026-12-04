<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { sesion } from "@/sesion";

const cargando = ref(false);
const error = ref("");
const resumen = ref({
  saldo: null,
  puntos: 0,
  premium_hasta: null,
  consultas_pendientes: 0,
  alertas_activas: 0,
  admin: null,
});

function contarConsultasPendientes(lista) {
  return (lista || []).filter((c) => ["reservada", "en_curso"].includes(c.estado)).length;
}

async function cargarPanel() {
  cargando.value = true;
  error.value = "";
  try {
    await sesion.refrescar();

    resumen.value.puntos = Number(sesion.perfil?.puntos || 0);
    resumen.value.premium_hasta = sesion.perfil?.premium_hasta || null;

    if (sesion.usuario?.rol !== "admin") {
      const creditos = await api("/creditos");
      resumen.value.saldo = creditos.saldo;
    }

    const consultas = await api("/consultas");
    resumen.value.consultas_pendientes = contarConsultasPendientes(consultas.consultas);

    if (["paciente", "profesional"].includes(sesion.usuario?.rol || "")) {
      const alertas = await api("/alertas");
      resumen.value.alertas_activas = (alertas.alertas || []).filter((a) => Number(a.activa) === 1).length;
    }

    if (sesion.usuario?.rol === "admin") {
      const admin = await api("/admin/resumen");
      resumen.value.admin = admin.resumen || null;
    }
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}

onMounted(cargarPanel);
</script>

<template>
  <section>
    <div class="d-flex flex-wrap justify-content-between align-items-center mb-3 gap-2">
      <h1 class="h4 mb-0">Panel</h1>
      <button type="button" class="btn btn-outline-dark btn-sm" @click="cargarPanel">Actualizar</button>
    </div>

    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
    <div v-if="cargando" class="text-secondary">Cargando resumen...</div>

    <div v-else class="row g-3">
      <div class="col-12">
        <div class="card shadow-sm">
          <div class="card-body">
            <h2 class="h6">Sesión actual</h2>
            <p class="mb-1"><strong>Nombre:</strong> {{ sesion.usuario?.nombre }}</p>
            <p class="mb-1"><strong>Correo:</strong> {{ sesion.usuario?.email }}</p>
            <p class="mb-0"><strong>Rol:</strong> {{ sesion.usuario?.rol }} · <strong>Estado:</strong> {{ sesion.usuario?.estado }}</p>
          </div>
        </div>
      </div>

      <template v-if="sesion.usuario?.rol === 'admin'">
        <div class="col-md-4">
          <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Pendientes</h3><p class="display-6 mb-0">{{ resumen.admin?.pendientes || 0 }}</p></div></div>
        </div>
        <div class="col-md-4">
          <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Aprobadas</h3><p class="display-6 mb-0">{{ resumen.admin?.aprobadas || 0 }}</p></div></div>
        </div>
        <div class="col-md-4">
          <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Rechazadas</h3><p class="display-6 mb-0">{{ resumen.admin?.rechazadas || 0 }}</p></div></div>
        </div>
      </template>

      <template v-else>
        <div class="col-md-4">
          <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Saldo</h3><p class="display-6 mb-0">{{ resumen.saldo || '0.00' }}</p></div></div>
        </div>
        <div class="col-md-4">
          <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Puntos</h3><p class="display-6 mb-0">{{ resumen.puntos }}</p></div></div>
        </div>
        <div class="col-md-4">
          <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Premium</h3><p class="mb-0">{{ resumen.premium_hasta || 'Sin premium activo' }}</p></div></div>
        </div>
      </template>

      <div class="col-md-6">
        <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Próximas consultas</h3><p class="display-6 mb-0">{{ resumen.consultas_pendientes }}</p></div></div>
      </div>
      <div class="col-md-6" v-if="sesion.usuario?.rol !== 'admin'">
        <div class="card shadow-sm"><div class="card-body"><h3 class="h6">Alertas activas</h3><p class="display-6 mb-0">{{ resumen.alertas_activas }}</p></div></div>
      </div>

      <div class="col-12" v-if="sesion.usuario?.rol === 'profesional' && sesion.usuario?.estado === 'pendiente'">
        <div class="alert alert-warning mb-0">
          Su solicitud profesional está pendiente de revisión por administración.
        </div>
      </div>
    </div>
  </section>
</template>
