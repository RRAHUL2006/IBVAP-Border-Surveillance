export const API_BASE_URL = "http://localhost:8000"

export async function fetchJson(endpoint: string, options?: RequestInit) {
  const url = `${API_BASE_URL}${endpoint}`
  const response = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  })

  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = body.detail || detail
    } catch {
      // ignore
    }
    throw new Error(detail)
  }

  return response.json()
}

/**
 * Upload a video file via multipart/form-data.
 * Returns { server_ref, original_name, size_bytes, source }
 */
export async function uploadVideo(file: File): Promise<{
  server_ref: string
  original_name: string
  size_bytes: number
  source: string
}> {
  const formData = new FormData()
  formData.append("file", file)

  const response = await fetch(`${API_BASE_URL}/api/processing/upload`, {
    method: "POST",
    body: formData,
    // Do NOT set Content-Type header — browser sets it with the boundary
  })

  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = body.detail || detail
    } catch {
      // ignore
    }
    throw new Error(detail)
  }

  return response.json()
}
