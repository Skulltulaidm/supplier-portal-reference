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

export type CreatedInvoice = Invoice & { upload: UploadPermission }

export class ApiError extends Error {}

const devToken = import.meta.env.VITE_DEV_TOKEN as string

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: { authorization: `Bearer ${devToken}`, 'content-type': 'application/json', ...init.headers },
  })
  if (!response.ok) {
    const problem = await response.json().catch(() => ({ detail: 'No fue posible completar la operación.' }))
    throw new ApiError(problem.detail)
  }
  return response.json()
}

export function createInvoice(invoice: NewInvoice, idempotencyKey: string): Promise<CreatedInvoice> {
  return request('/v1/invoices', {
    method: 'POST',
    body: JSON.stringify(invoice),
    headers: { 'idempotency-key': idempotencyKey },
  })
}

export async function uploadInvoiceFile(upload: UploadPermission, file: File): Promise<void> {
  const response = await fetch(upload.url, { method: upload.method, headers: upload.headers, body: file })
  if (!response.ok) throw new ApiError('No se pudo subir el archivo. Inténtalo de nuevo.')
}

export function listInvoices(): Promise<Invoice[]> {
  return request('/v1/invoices')
}
