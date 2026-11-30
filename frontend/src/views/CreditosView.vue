<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const saldo = ref("0.00");
const saldoCentavos = ref(0);
const movimientos = ref([]);
const mensaje = ref("");
const error = ref("");
const transferencia = ref({ email_destino: "", monto_centavos: 0, descripcion: "Transferencia de créditos" });

async function cargar() {
  error.value = "";
  try {
    const datos = await api("/creditos");
    saldo.value = datos.saldo;
    saldoCentavos.value = Number(datos.saldo_centavos || 0);
    movimientos.value = datos.movimientos || [];
  } catch (e) {
    error.value = e.message;
  }
}

async function transferir() {
  mensaje.value = "";
  error.value = "";
  if (!transferencia.value.email_destino.includes("@")) return (error.value = "Debe ingresar un correo destino válido.");
  if (Number(transferencia.value.monto_centavos) <= 0) return (error.value = "El monto debe ser mayor que cero.");
  try {
    const r = await api("/creditos/transferir", {
      metodo: "POST",
      cuerpo: {
        email_destino: transferencia.value.email_destino.trim(),
        monto_centavos: Number(transferencia.value.monto_centavos),
        descripcion: transferencia.value.descripcion,
      },
    });
    mensaje.value = r.mensaje;
    await cargar();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(cargar);
</script>

<template>
  <section>
    <h1 class="h4 mb-3">Créditos</h1>
    <div v-if="mensaje" class="alert alert-success py-2">{{ mensaje }}</div>
    <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Saldo actual</h2>
      <p class="display-6 mb-0">{{ saldo }} créditos</p>
      <small class="text-secondary">{{ saldoCentavos }} centavos</small>
    </div></div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Transferir créditos</h2>
      <form class="row g-2" @submit.prevent="transferir">
        <div class="col-md-4"><input class="form-control" type="email" placeholder="Correo destino" v-model="transferencia.email_destino" required /></div>
        <div class="col-md-3"><input class="form-control" type="number" min="1" placeholder="Monto centavos" v-model.number="transferencia.monto_centavos" required /></div>
        <div class="col-md-3"><input class="form-control" placeholder="Descripción" v-model="transferencia.descripcion" /></div>
        <div class="col-md-2"><button class="btn btn-dark w-100">Transferir</button></div>
      </form>
    </div></div>

    <div class="card shadow-sm"><div class="card-body">
      <h2 class="h6">Historial de movimientos</h2>
      <div class="table-responsive"><table class="table table-sm mb-0"><thead><tr><th>ID</th><th>Tipo</th><th>Monto</th><th>Saldo resultante</th><th>Descripción</th><th>Fecha</th></tr></thead><tbody>
        <tr v-for="m in movimientos" :key="m.id"><td>{{ m.id }}</td><td>{{ m.tipo }}</td><td>{{ m.monto_centavos }}</td><td>{{ m.saldo_resultante_centavos }}</td><td>{{ m.descripcion }}</td><td>{{ m.creado_en }}</td></tr>
        <tr v-if="movimientos.length===0"><td colspan="6" class="text-secondary">Sin movimientos registrados.</td></tr>
      </tbody></table></div>
    </div></div>
  </section>
</template>
