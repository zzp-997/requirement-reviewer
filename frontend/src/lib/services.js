import { request } from './api.js';

const base = '/api/rag';
const segment = (value) => encodeURIComponent(value);
const get = (path, options) => request(`${base}${path}`, options);
const post = (path, payload) => request(`${base}${path}`, { payload });

// Endpoint ownership lives here; pages retain business payloads and confirmations.
export const knowledgeApi = {
  status: (options) => get('/status', options),
  setup: (options) => get('/setup', options),
  documents: (options) => get('/documents', options),
  source: (source, options) => get(`/document?${new URLSearchParams({ source })}`, options),
  changeStatus: (id, payload) => post(`/documents/${segment(id)}/status`, payload),
};

export const questionApi = {
  rerank: (options) => get('/rerank/status', options),
  cases: (options) => get('/evaluation/cases', options),
  baseline: (id) => get(`/evaluation/baseline/${segment(id)}`),
  record: (id) => get(`/evaluation/runs/${segment(id)}`),
  ask: (payload) => post('/ask', payload),
  search: (payload) => post('/search', payload),
  runCase: (payload) => post('/evaluation/run', payload),
  saveReview: (payload) => post('/evaluation/reviews', payload),
  bm25: (payload) => post('/bm25/search', payload),
};

export const reviewApi = {
  list: (options) => get('/reviews', options),
  read: (id, options) => get(`/reviews/${segment(id)}`, options),
  preview: (payload) => post('/reviews/preview', payload),
  retrieve: (id, payload) => post(`/reviews/${segment(id)}/retrieve`, payload),
  prepare: (id) => post(`/reviews/${segment(id)}/assessment/preview`, {}),
  assess: (id, payload) => post(`/reviews/${segment(id)}/assessment`, payload),
  saveReview: (id, payload) => post(`/reviews/${segment(id)}/assessment/review`, payload),
};

export const uploadApi = {
  list: (options) => get('/uploads', options),
  read: (id) => get(`/uploads/${segment(id)}`),
  preview: (form) => request(`${base}/uploads/preview`, { form }),
  repreview: (id, payload) => post(`/uploads/${segment(id)}/preview`, payload),
  plan: (id, target, options) =>
    get(
      target
        ? `/uploads/${segment(id)}/update-plan?${new URLSearchParams(target)}`
        : `/uploads/${segment(id)}/ingestion`,
      options,
    ),
  publish: (id, payload, update = false) =>
    post(`/uploads/${segment(id)}/${update ? 'publish-version' : 'ingest'}`, payload),
};
