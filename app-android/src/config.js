/**
 * API 根地址（不含 /api；由请求层拼接）。
 * App 真机：直连生产 https://www.rysenworks.com
 * H5/Chrome 本地：走同源空基址 + Vite 代理，规避浏览器 CORS（生产未放行 localhost）
 */
// #ifdef H5
export const API_BASE_URL = ''
// #endif
// #ifndef H5
export const API_BASE_URL = 'https://www.rysenworks.com'
// #endif
