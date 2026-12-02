import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { createInvoice, listInvoices, uploadInvoiceFile, type Invoice } from './api'

// La API devuelve códigos en inglés; aquí se traducen al texto que ve la persona.
const STATUS_LABELS: Record<string, string> = { received: 'Recibida', rejected: 'Rechazada' }
const SCAN_LABELS: Record<string, string> = { pending: 'En revisión', clean: 'Sin amenazas', blocked: 'Bloqueado' }

// Pantalla única: formulario para registrar una factura y tabla con las facturas del proveedor.
export default function App() {
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [message, setMessage] = useState('')

  // useCallback conserva la misma función entre renderizados para que useEffect no se repita sin necesidad.
  const refresh = useCallback(() => listInvoices().then(setInvoices).catch((error) => setMessage(error.message)), [])

  // Se ejecuta al abrir la página: carga la lista de facturas.
  useEffect(() => {
    refresh()
  }, [refresh])

  async function submit(event: FormEvent<HTMLFormElement>) {
    // Evita que el navegador recargue la página al enviar el formulario.
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const file = form.get('file') as File
    try {
      // Paso 1: registrar la factura en la API. Responde con el id y el permiso de subida.
      const created = await createInvoice(
        {
          sat_uuid: String(form.get('sat_uuid')),
          total: String(form.get('total')),
          currency: String(form.get('currency')),
        },
        crypto.randomUUID(),
      )
      // Paso 2: subir el XML directo a Blob Storage con ese permiso.
      await uploadInvoiceFile(created.upload, file)
      // El resultado del escaneo llega después; por eso al inicio el archivo dice "En revisión".
      setMessage('Factura registrada. El archivo se está revisando.')
      await refresh()
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Ocurrió un error inesperado.')
    }
  }

  return (
    <main>
      <h1>Facturas</h1>
      <form onSubmit={submit}>
        <label>
          UUID del SAT
          <input name="sat_uuid" defaultValue={crypto.randomUUID()} required />
        </label>
        <label>
          Total
          <input name="total" inputMode="decimal" pattern="\d+(\.\d{1,2})?" defaultValue="1160.00" required />
        </label>
        <label>
          Moneda
          <input name="currency" pattern="[A-Z]{3}" defaultValue="MXN" required />
        </label>
        <label>
          Archivo XML
          <input name="file" type="file" accept=".xml" required />
        </label>
        <button type="submit">Registrar factura</button>
      </form>
      {message && <p role="status">{message}</p>}
      <table>
        <thead>
          <tr>
            <th>UUID del SAT</th>
            <th>Total</th>
            <th>Estado</th>
            <th>Archivo</th>
          </tr>
        </thead>
        <tbody>
          {invoices.map((invoice) => (
            <tr key={invoice.id}>
              <td>{invoice.sat_uuid}</td>
              <td>
                {invoice.total} {invoice.currency}
              </td>
              <td>{STATUS_LABELS[invoice.status]}</td>
              <td>{SCAN_LABELS[invoice.scan_status]}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <button type="button" onClick={refresh}>
        Actualizar
      </button>
    </main>
  )
}
