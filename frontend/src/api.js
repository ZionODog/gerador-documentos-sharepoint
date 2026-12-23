import axios from 'axios';

const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || 'http://localhost:5000',
});

/** Com responseType blob, o erro da API também chega como arquivo. */
export async function mensagemDeErro(erro, padrao) {
  const dados = erro.response?.data;
  try {
    const corpo = dados instanceof Blob ? JSON.parse(await dados.text()) : dados;
    return corpo?.error || padrao;
  } catch {
    return padrao;
  }
}

export function baixar(resposta, nomePadrao) {
  const cabecalho = resposta.headers['content-disposition'] || '';
  const nome = cabecalho.match(/filename="?([^";]+)"?/)?.[1] || nomePadrao;
  const url = URL.createObjectURL(resposta.data);
  const link = document.createElement('a');
  link.href = url;
  link.download = nome;
  link.click();
  URL.revokeObjectURL(url);
}

export default api;
