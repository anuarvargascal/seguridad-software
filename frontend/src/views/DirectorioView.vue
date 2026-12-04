<script setup>
import { onMounted, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { api } from "@/api";
import { sesion } from "@/sesion";

const route = useRoute();
const router = useRouter();

const termino = ref(String(route.query.q || ""));
const resultados = ref([]);
const disponibilidad = reactive({});
const cargandoDisponibilidad = reactive({});
const error = ref("");
const mensaje = ref("");

function formatoMoneda(centavos) {
  return `${(Number(centavos || 0) / 100).toFixed(2)} créditos`;
}

async function buscar() {
  error.value = "";
  mensaje.value = "";
  router.replace({ query: termino.value.trim() ? { q: termino.value.trim() } : {} });
  try {
    const datos = await api(`/directorio?q=${encodeURIComponent(termino.value.trim())}`);
    resultados.value = datos.resultados || [];
  } catch (e) {
    error.value = e.message;
  }
}

async function verDisponibilidad(profesionalId) {
  cargandoDisponibilidad[profesionalId] = true;
  error.value = "";
  try {
    const datos = await api(`/profesionales/${profesionalId}/disponibilidad`);
    disponibilidad[profesionalId] = datos.disponibilidad || [];
  } catch (e) {
    error.value = e.message;
  } finally {
    cargandoDisponibilidad[profesionalId] = false;
  }
}

async function reservar(espacioId) {
  mensaje.value = "";
  error.value = "";
  try {
    const datos = await api("/consultas", {
      metodo: "POST",
      cuerpo: { disponibilidad_id: espacioId },
    });
    mensaje.value = datos.mensaje || "Reserva realizada.";
    await buscar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(buscar);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Directorio de profesionales</h1>

    <form class="row g-2 mb-3" @submit.prevent="buscar">
      <div class="col-md-8 col-lg-6">
        <label class="visually-hidden" for="directorio-termino">Buscar por nombre</label>
        <input id="directorio-termino" v-model="termino" class="form-control" placeholder="Buscar por nombre" />
      </div>
      <div class="col-md-auto">
        <button type="submit" class="btn btn-dark">Buscar</button>
      </div>
    </form>

    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="row g-3">
      <div v-for="prof in resultados" :key="prof.id" class="col-12">
        <div class="card shadow-sm">
          <div class="card-body">
            <div class="d-flex flex-wrap justify-content-between align-items-start gap-2">
              <div>
                <h2 class="h6 mb-1">{{ prof.nombre }}</h2>
                <p class="small text-secondary mb-0">
                  Disponibilidad: {{ prof.disponibilidad_count }} espacios
                  · Costo desde {{ formatoMoneda(prof.costo_desde_centavos) }}
                </p>
              </div>
              <button type="button" class="btn btn-outline-dark btn-sm" @click="verDisponibilidad(prof.id)">
                {{ cargandoDisponibilidad[prof.id] ? "Consultando..." : "Ver disponibilidad" }}
              </button>
            </div>

            <div v-if="disponibilidad[prof.id]" class="table-responsive mt-3">
              <table class="table table-sm align-middle mb-0">
                <thead>
                  <tr>
                    <th>Inicio</th>
                    <th>Fin</th>
                    <th>Costo</th>
                    <th class="text-end">Acción</th>
                  </tr>
                </thead>
                <tbody>
                  <tr v-for="espacio in disponibilidad[prof.id]" :key="espacio.id">
                    <td>{{ espacio.inicio }}</td>
                    <td>{{ espacio.fin }}</td>
                    <td>{{ formatoMoneda(espacio.costo_centavos) }}</td>
                    <td class="text-end">
                      <button
                        type="button"
                        v-if="sesion.usuario?.rol === 'paciente'"
                        class="btn btn-primary btn-sm"
                        @click="reservar(espacio.id)"
                      >
                        Reservar
                      </button>
                      <span v-else class="small text-secondary">Solo pacientes</span>
                    </td>
                  </tr>
                  <tr v-if="disponibilidad[prof.id].length === 0">
                    <td colspan="4" class="text-secondary">No hay espacios futuros disponibles.</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div v-if="resultados.length === 0" class="col-12 text-secondary">No hay resultados para la búsqueda actual.</div>
    </div>
  </section>
</template>
