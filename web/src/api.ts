// Tipos que describen lo que devuelve la API (ver api/src/portal/modules/invoices/schemas.py).
export interface Invoice {
  id: string
  sat_uuid: string
  total: string
  currency: string
  status: string
  scan_status: string
  created_at: string
}

export interface NewInvoice {
  sat_uuid: string
  total: string
  currency: string
}

interface UploadPermission {
  url: string
  method: string
  headers: Record<string, string>
}

// Permiso temporal para subir el archivo directo a Blob Storage (no pasa por la API).
export type CreatedInvoice = Invoice & { upload: UploadPermission }

export class ApiError extends Error {}

// Token de DESARROLLO: viene de .env.local. En producción el navegador no maneja tokens;
// usará una cookie de sesión que entrega la API.
const devToken = import.meta.env.VITE_DEV_TOKEN as string

// Función común para llamar a la API: agrega el token y convierte los errores en mensajes.
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { authorization: `Bearer ${devToken}`, 'content-type': 'application/json', ...init.headers },
  })
  if (!response.ok) {
    // La API responde los errores como JSON con un campo `detail` ya escrito en español.
    const problem = await response.json().catch(() => ({ detail: 'No fue posible completar la operación.' }))
    throw new ApiError(problem.detail)
  }
  return response.json()
}

// La Idempotency-Key identifica este intento: si se repite la petición con la misma llave, la API
// no crea una segunda factura.
export function createInvoice(invoice: NewInvoice, idempotencyKey: string): Promise<CreatedInvoice> {
  return request('/v1/invoices', {
    method: 'POST',
    body: JSON.stringify(invoice),
    headers: { 'idempotency-key': idempotencyKey },
  })
}

// Sube el XML directo a Blob Storage usando la URL firmada que entregó la API.
export async function uploadInvoiceFile(upload: UploadPermission, file: File): Promise<void> {
  const response = await fetch(upload.url, { method: upload.method, headers: upload.headers, body: file })
  if (!response.ok) throw new ApiError('No se pudo subir el archivo. Inténtalo de nuevo.')
}

export function listInvoices(): Promise<Invoice[]> {
  return request('/v1/invoices')
}
