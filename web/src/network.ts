export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details: string[] = []) {
    super(message);
  }
}
/** No answer at all: offline, server down, or timed out. */
export class NetworkError extends Error {}
