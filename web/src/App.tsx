import { useCallback, useEffect, useState, type FormEvent } from 'react'
import { createInvoice, listInvoices, uploadInvoiceFile, type Invoice } from './api'

const STATUS_LABELS: Record<string, string> = { received: 'Recibida', rejected: 'Rechazada' }
const SCAN_LABELS: Record<string, string> = { pending: 'En revisión', clean: 'Sin amenazas', blocked: 'Bloqueado' }

export default function App() {
  const [invoices, setInvoices] = useState<Invoice[]>([])
  const [message, setMessage] = useState('')

  const refresh = useCallback(() => listInvoices().then(setInvoices).catch((error) => setMessage(error.message)), [])

  useEffect(() => {
    refresh()
  }, [refresh])

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const file = form.get('file') as File
    try {
      const created = await createInvoice(
        {
          sat_uuid: String(form.get('sat_uuid')),
          total: String(form.get('total')),
          currency: String(form.get('currency')),
        },
        crypto.randomUUID(),
      )
      await uploadInvoiceFile(created.upload, file)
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
