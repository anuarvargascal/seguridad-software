<script setup>
import { onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import { api } from "@/api";

const route = useRoute();
const idConsulta = Number(route.params.id);

const consulta = ref(null);
const metricas = ref([]);
const formulario = ref({ diagnostico_resumen: "", notas_clinicas: "" });
const mensaje = ref("");
const error = ref("");

async function cargarDetalle() {
  error.value = "";
  try {
    consulta.value = (await api(`/consultas/${idConsulta}`)).consulta;
    formulario.value.diagnostico_resumen = consulta.value.diagnostico_resumen || "";
    formulario.value.notas_clinicas = consulta.value.notas_clinicas || "";
  } catch (e) {
    error.value = e.message;
  }
}

async function iniciar() {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/consultas/${idConsulta}/iniciar`, { metodo: "POST" })).mensaje;
    await cargarDetalle();
  } catch (e) {
    error.value = e.message;
  }
}

async function cargarMetricas() {
  mensaje.value = "";
  error.value = "";
  try {
    metricas.value = (await api(`/consultas/${idConsulta}/metricas`)).metricas || [];
  } catch (e) {
    error.value = e.message;
  }
}

async function guardarAtencion() {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/consultas/${idConsulta}/atencion`, { metodo: "PUT", cuerpo: formulario.value })).mensaje;
    await cargarDetalle();
  } catch (e) {
    error.value = e.message;
  }
}

async function finalizar() {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/consultas/${idConsulta}/finalizar`, { metodo: "POST" })).mensaje;
    await cargarDetalle();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargarDetalle);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Atención de consulta</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div v-if="consulta" class="row g-3">
      <div class="col-lg-5">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Consulta #{{ consulta.id }}</h2>
          <p class="mb-1"><strong>Estado:</strong> {{ consulta.estado }}</p>
          <p class="mb-1"><strong>Consentimiento:</strong> {{ consulta.consentimiento_metricas ? 'Otorgado' : 'No otorgado' }}</p>
          <p class="mb-3"><strong>Paciente:</strong> {{ consulta.paciente_nombre || consulta.paciente_id }}</p>
          <div class="d-flex gap-2 flex-wrap">
            <button type="button" class="btn btn-outline-dark btn-sm" @click="iniciar">Iniciar</button>
            <button type="button" class="btn btn-outline-secondary btn-sm" @click="cargarMetricas">Ver métricas</button>
            <button type="button" class="btn btn-success btn-sm" @click="finalizar">Finalizar</button>
          </div>
        </div></div>
      </div>

      <div class="col-lg-7">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Registro clínico</h2>
          <div class="mb-2"><label class="form-label" for="diagnostico-resumen">Diagnóstico resumido</label><input id="diagnostico-resumen" class="form-control" v-model="formulario.diagnostico_resumen" maxlength="500" /></div>
          <div class="mb-2"><label class="form-label" for="notas-clinicas">Notas clínicas</label><textarea id="notas-clinicas" class="form-control" rows="4" v-model="formulario.notas_clinicas"></textarea></div>
          <button type="button" class="btn btn-dark btn-sm" @click="guardarAtencion">Guardar atención</button>
        </div></div>
      </div>

      <div class="col-12">
        <div class="card shadow-sm"><div class="card-body">
          <h2 class="h6">Métricas del paciente (según consentimiento)</h2>
          <div class="table-responsive"><table class="table table-sm mb-0"><thead><tr><th>Tipo</th><th>Valor</th><th>Unidad</th><th>Fecha</th></tr></thead><tbody>
            <tr v-for="m in metricas" :key="m.id"><td>{{ m.tipo }}</td><td>{{ m.valor }}</td><td>{{ m.unidad }}</td><td>{{ m.medida_en }}</td></tr>
            <tr v-if="metricas.length===0"><td colspan="4" class="text-secondary">Sin métricas cargadas o sin consentimiento.</td></tr>
          </tbody></table></div>
        </div></div>
      </div>
    </div>
  </section>
</template>
