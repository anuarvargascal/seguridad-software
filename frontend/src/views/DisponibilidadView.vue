<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const lista = ref([]);
const mensaje = ref("");
const error = ref("");
const formulario = ref({ inicio: "", fin: "", costo_centavos: 8000 });

async function cargar() {
  error.value = "";
  try {
    lista.value = (await api("/disponibilidad")).disponibilidad || [];
  } catch (e) {
    error.value = e.message;
  }
}

async function crear() {
  mensaje.value = "";
  error.value = "";
  if (!formulario.value.inicio || !formulario.value.fin) return (error.value = "Inicio y fin son obligatorios.");
  if (Number(formulario.value.costo_centavos) < 0) return (error.value = "El costo no puede ser negativo.");
  try {
    mensaje.value = (await api("/disponibilidad", { metodo: "POST", cuerpo: { ...formulario.value, costo_centavos: Number(formulario.value.costo_centavos) } })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

async function eliminar(id) {
  mensaje.value = "";
  error.value = "";
  try {
    mensaje.value = (await api(`/disponibilidad/${id}`, { metodo: "DELETE" })).mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Disponibilidad profesional</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Publicar espacio</h2>
      <form class="row g-2" @submit.prevent="crear">
        <div class="col-md-4"><label class="form-label" for="disponibilidad-inicio">Inicio</label><input id="disponibilidad-inicio" type="datetime-local" class="form-control" v-model="formulario.inicio" required /></div>
        <div class="col-md-4"><label class="form-label" for="disponibilidad-fin">Fin</label><input id="disponibilidad-fin" type="datetime-local" class="form-control" v-model="formulario.fin" required /></div>
        <div class="col-md-2"><label class="form-label" for="disponibilidad-costo">Costo centavos</label><input id="disponibilidad-costo" type="number" min="0" class="form-control" v-model.number="formulario.costo_centavos" /></div>
        <div class="col-md-2 d-flex align-items-end"><button type="submit" class="btn btn-dark w-100">Publicar</button></div>
      </form>
    </div></div>

    <div class="card shadow-sm"><div class="card-body">
      <h2 class="h6">Mis espacios</h2>
      <div class="table-responsive"><table class="table table-sm"><thead><tr><th>Inicio</th><th>Fin</th><th>Costo</th><th>Estado</th><th></th></tr></thead><tbody>
        <tr v-for="d in lista" :key="d.id"><td>{{ d.inicio }}</td><td>{{ d.fin }}</td><td>{{ d.costo_centavos }}</td><td>{{ d.estado }}</td><td><button type="button" v-if="d.estado==='disponible'" class="btn btn-outline-danger btn-sm" @click="eliminar(d.id)">Eliminar</button></td></tr>
        <tr v-if="lista.length===0"><td colspan="5" class="text-secondary">No hay disponibilidades cargadas.</td></tr>
      </tbody></table></div>
    </div></div>
  </section>
</template>
