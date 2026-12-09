import { Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';

// Endereço do backend Flask.
// - EXPO_PUBLIC_API_URL, se existir (ex.: celular de verdade: crie frontend/.env com
//   EXPO_PUBLIC_API_URL=http://192.168.0.10:5000, o IP do PC na rede Wi-Fi).
// - Site publicado (Vercel): a API fica no mesmo endereço do site, então usa caminho
//   relativo ("" + "/api/...").
// - No navegador do PC: http://localhost:5000
// - No emulador Android: http://10.0.2.2:5000
function enderecoDaApi() {
  if (process.env.EXPO_PUBLIC_API_URL) return process.env.EXPO_PUBLIC_API_URL;
  if (Platform.OS === 'web' && typeof window !== 'undefined') {
    const host = window.location.hostname;
    if (host !== 'localhost' && host !== '127.0.0.1') return '';
  }
  return Platform.OS === 'android' ? 'http://10.0.2.2:5000' : 'http://localhost:5000';
}
export const API_URL = enderecoDaApi().replace(/\/$/, '');

// ---------- login guardado no aparelho ----------
// O token fica salvo no aparelho (localStorage no navegador) para a pessoa
// não precisar entrar de novo toda vez que abrir o app.
const CHAVE = 'tempo-de-oracao:login';
let token = null;
let aoExpirar = () => {};

export async function carregarLogin() {
  try {
    const salvo = JSON.parse((await AsyncStorage.getItem(CHAVE)) || 'null');
    token = salvo?.token || null;
    return salvo?.usuario && token ? salvo.usuario : null;
  } catch {
    return null;
  }
}

async function guardarLogin(dados) {
  token = dados.token;
  await AsyncStorage.setItem(CHAVE, JSON.stringify(dados));
  return dados.usuario;
}

export async function sair() {
  token = null;
  await AsyncStorage.removeItem(CHAVE);
}

// chamado quando o servidor diz que o login não vale mais (expirou, etc.)
export function quandoLoginExpirar(funcao) {
  aoExpirar = funcao;
}

// ---------- chamadas ----------

async function pedir(caminho, opcoes = {}) {
  let resposta;
  try {
    resposta = await fetch(`${API_URL}${caminho}`, {
      ...opcoes,
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
  } catch {
    if (!API_URL) throw new Error('Não consegui falar com o servidor. Confira sua internet e tente de novo.');
    throw new Error(`Não consegui falar com o servidor (${API_URL}). O Flask está rodando?`);
  }
  const dados = await resposta.json().catch(() => ({}));
  if (resposta.status === 401 && token) {
    await sair();
    aoExpirar(dados.erro);
  }
  if (!resposta.ok) {
    throw new Error(dados.erro || `Erro ${resposta.status} no servidor`);
  }
  return dados;
}

export const cadastrar = (email, senha) =>
  pedir('/api/cadastro', { method: 'POST', body: JSON.stringify({ email, senha }) }).then(guardarLogin);

export const entrar = (email, senha) =>
  pedir('/api/login', { method: 'POST', body: JSON.stringify({ email, senha }) }).then(guardarLogin);

// ---------- recuperação de senha ----------
// passo 1: o servidor manda um código de 6 dígitos para o email (se a conta existir)
export const pedirCodigoSenha = (email) =>
  pedir('/api/senha/esqueci', { method: 'POST', body: JSON.stringify({ email }) });

// passo 2: troca a senha com o código e já deixa a pessoa logada
export const redefinirSenha = (email, codigo, novaSenha) =>
  pedir('/api/senha/redefinir', {
    method: 'POST',
    body: JSON.stringify({ email, codigo, nova_senha: novaSenha }),
  }).then(guardarLogin);

export const listarSessoes =() => pedir('/api/sessoes?limite=30');

// fuso do usuário em minutos (ex.: Teresina = -180)
const tz = () => -new Date().getTimezoneOffset();

export const buscarResumo = () => pedir(`/api/resumo?tz=${tz()}`);

// dashboard só da pessoa logada: periodo 'semana' | 'mes'; deslocamento 0 = atual, 1 = anterior...
export const buscarDashboard = (periodo, deslocamento = 0) =>
  pedir(`/api/dashboard?periodo=${periodo}&deslocamento=${deslocamento}&tz=${tz()}`);

// confere a conta no servidor (ex.: se virou administradora) e atualiza o login guardado
export async function atualizarConta() {
  const usuario = await pedir('/api/eu');
  const salvo = JSON.parse((await AsyncStorage.getItem(CHAVE)) || 'null');
  if (salvo?.token) await AsyncStorage.setItem(CHAVE, JSON.stringify({ ...salvo, usuario }));
  return usuario;
}

export const salvarSessao = (sessao) => pedir('/api/sessoes', { method: 'POST', body: JSON.stringify(sessao) });

export const excluirSessao = (id) => pedir(`/api/sessoes/${id}`, { method: 'DELETE' });

// endereço completo de um caminho da API (ex.: a imagem de um aviso)
export const urlCompleta = (caminho) => `${API_URL}${caminho}`;

// ---------- avisos da igreja (vêm da pasta avisos/ do servidor; no app, só leitura) ----------
export const listarAvisos = () => pedir('/api/avisos');

// ---------- metas de oração (de cada pessoa) ----------
export const listarMetas = () => pedir(`/api/metas?tz=${tz()}`);
export const criarMeta = (meta) => pedir(`/api/metas?tz=${tz()}`, { method: 'POST', body: JSON.stringify(meta) });
export const editarMeta = (id, campos) =>
  pedir(`/api/metas/${id}?tz=${tz()}`, { method: 'PUT', body: JSON.stringify(campos) });
export const excluirMeta = (id) => pedir(`/api/metas/${id}`, { method: 'DELETE' });

// ---------- pedidos de oração (mural de todos) ----------
export const listarPedidos = () => pedir('/api/pedidos');
export const criarPedido = (texto, anonimo) =>
  pedir('/api/pedidos', { method: 'POST', body: JSON.stringify({ texto, anonimo: !!anonimo }) });
// liga/desliga o "Estou orando" e devolve o pedido atualizado
export const orarPeloPedido = (id) => pedir(`/api/pedidos/${id}/orar`, { method: 'POST' });
export const excluirPedido = (id) => pedir(`/api/pedidos/${id}`, { method: 'DELETE' });
