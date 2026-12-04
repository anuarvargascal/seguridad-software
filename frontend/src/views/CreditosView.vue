<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const saldo = ref("0.00");
const saldoCentavos = ref(0);
const movimientos = ref([]);
const transferencias = ref({ salientes: [], entrantes: [] });
const codigo = ref("");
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

async function cargarTransferencias() {
  try {
    transferencias.value = await api("/creditos/transferencias");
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
    transferencia.value.email_destino = "";
    transferencia.value.monto_centavos = 0;
    await cargar();
    await cargarTransferencias();
  } catch (e) {
    error.value = e.message;
  }
}

async function confirmar() {
  mensaje.value = "";
  error.value = "";
  if (!codigo.value.trim()) return (error.value = "Ingrese el código recibido por correo.");
  try {
    const r = await api("/creditos/transferencias/confirmar", { metodo: "POST", cuerpo: { token: codigo.value.trim() } });
    mensaje.value = r.mensaje;
    codigo.value = "";
    await cargar();
    await cargarTransferencias();
  } catch (e) {
    error.value = e.message;
  }
}

async function cancelar(referencia) {
  mensaje.value = "";
  error.value = "";
  try {
    const r = await api("/creditos/transferencias/cancelar", { metodo: "POST", cuerpo: { referencia } });
    mensaje.value = r.mensaje;
    await cargarTransferencias();
  } catch (e) {
    error.value = e.message;
  }
}

onMounted(async () => {
  await cargar();
  await cargarTransferencias();
});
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
      <p class="small text-secondary mb-2">
        La transferencia queda pendiente hasta que el destinatario la confirme con el código que recibe por correo.
      </p>
      <form class="row g-2" @submit.prevent="transferir">
        <div class="col-md-4"><label class="visually-hidden" for="transferencia-correo-destino">Correo destino</label><input id="transferencia-correo-destino" class="form-control" type="email" placeholder="Correo destino" v-model="transferencia.email_destino" required /></div>
        <div class="col-md-3"><label class="visually-hidden" for="transferencia-monto">Monto centavos</label><input id="transferencia-monto" class="form-control" type="number" min="1" placeholder="Monto centavos" v-model.number="transferencia.monto_centavos" required /></div>
        <div class="col-md-3"><label class="visually-hidden" for="transferencia-descripcion">Descripción</label><input id="transferencia-descripcion" class="form-control" placeholder="Descripción" v-model="transferencia.descripcion" /></div>
        <div class="col-md-2"><button type="submit" class="btn btn-dark w-100">Solicitar</button></div>
      </form>
    </div></div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Confirmar una transferencia recibida</h2>
      <form class="row g-2" @submit.prevent="confirmar">
        <div class="col-md-8"><label class="visually-hidden" for="confirmar-codigo">Código de confirmación</label><input id="confirmar-codigo" class="form-control" placeholder="Código de confirmación recibido por correo" v-model="codigo" /></div>
        <div class="col-md-4"><button type="submit" class="btn btn-outline-dark w-100">Confirmar</button></div>
      </form>
      <div v-if="transferencias.entrantes?.length" class="table-responsive mt-3">
        <table class="table table-sm mb-0"><thead><tr><th>Monto</th><th>Descripción</th><th>Vence</th></tr></thead><tbody>
          <tr v-for="t in transferencias.entrantes" :key="t.referencia"><td>{{ t.monto_centavos }}</td><td>{{ t.descripcion }}</td><td>{{ t.expira_en }}</td></tr>
        </tbody></table>
      </div>
    </div></div>

    <div class="card shadow-sm mb-3"><div class="card-body">
      <h2 class="h6">Solicitudes enviadas</h2>
      <div class="table-responsive"><table class="table table-sm mb-0"><thead><tr><th>Referencia</th><th>Destino</th><th>Monto</th><th>Estado</th><th>Vence</th><th></th></tr></thead><tbody>
        <tr v-for="t in transferencias.salientes" :key="t.referencia">
          <td>{{ t.referencia }}</td><td>{{ t.email_destino }}</td><td>{{ t.monto_centavos }}</td><td>{{ t.estado }}</td><td>{{ t.expira_en }}</td>
          <td><button type="button" v-if="t.estado === 'pendiente'" class="btn btn-outline-danger btn-sm" @click="cancelar(t.referencia)">Cancelar</button></td>
        </tr>
        <tr v-if="!transferencias.salientes?.length"><td colspan="6" class="text-secondary">Sin solicitudes enviadas.</td></tr>
      </tbody></table></div>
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
