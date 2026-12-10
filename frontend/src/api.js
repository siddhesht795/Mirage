export function authHeaders() { return { Authorization: 'Bearer ' + (localStorage.getItem('auth_token') || '') }; }
export async function apiFetch(url, options = {}) {
 const response = await fetch(url, {...options, headers: {...authHeaders(), ...options.headers}});
 if (response.status === 401) { window.dispatchEvent(new Event('mirage:signout')); throw new Error('Your session expired. Sign in again.'); }
 return response;
}
