/**
 * lite_studio runtime configuration
 *
 * Call `configureStudio({ baseURL })` before using any services.
 * The default baseURL points to localhost for development convenience.
 */

let _baseURL = 'http://localhost:8080'

export function configureStudio(options: { baseURL: string }) {
  _baseURL = options.baseURL
}

export function getBaseURL(): string {
  return _baseURL
}
