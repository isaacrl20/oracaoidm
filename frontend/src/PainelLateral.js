import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Image, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { criarMeta, editarMeta, excluirMeta, listarMetas, urlCompleta } from './api';
import { cores } from './cores';
import { dataCurta, duracaoCurta } from './formato';

const PERIODOS = [
  ['dia', '/ dia'],
  ['semana', '/ semana'],
  ['mes', '/ mês'],
];
const NOME_PERIODO = { dia: 'hoje', semana: 'nesta semana', mes: 'neste mês' };

// Barra lateral à esquerda (ou guia "Metas" no celular): avisos da igreja e metas de oração.
// - avisos / carregandoAvisos / erroAvisos: vêm do App (a mesma lista da guia Avisos).
// - onAbrirAviso(id): abre a guia Avisos já rolada até o aviso.
// - versao: muda quando uma sessão é salva/excluída, para recalcular as metas.
export default function PainelLateral({ avisos, carregandoAvisos, erroAvisos, onAbrirAviso, versao }) {
  return (
    <ScrollView contentContainerStyle={estilos.rolagem} keyboardShouldPersistTaps="handled">
      <Avisos avisos={avisos} carregando={carregandoAvisos} erro={erroAvisos} onAbrir={onAbrirAviso} />
      <Metas versao={versao} />
    </ScrollView>
  );
}

// ---------- seção que abre e fecha ----------
function Secao({ titulo, contador, acao, children }) {
  const [aberta, setAberta] = useState(true);
  return (
    <View style={estilos.secao}>
      <View style={estilos.secaoTopo}>
        <Pressable onPress={() => setAberta(!aberta)} style={estilos.secaoTituloBotao}>
          <Text style={estilos.seta}>{aberta ? '▾' : '▸'}</Text>
          <Text style={estilos.secaoTitulo}>{titulo}</Text>
          {contador > 0 && (
            <View style={estilos.contador}>
              <Text style={estilos.contadorTexto}>{contador}</Text>
            </View>
          )}
        </Pressable>
        {aberta && acao}
      </View>
      {aberta && children}
    </View>
  );
}

// Botão compacto (contorno dourado), usado também na guia Avisos e nos pedidos de oração.
export function BotaoPequeno({ texto, onPress, principal, perigo, carregando, desativado }) {
  return (
    <Pressable
      onPress={onPress}
      disabled={carregando || desativado}
      style={({ pressed }) => [
        estilos.botaoPequeno,
        principal && estilos.botaoPequenoPrincipal,
        desativado && { opacity: 0.45 },
        pressed && { opacity: 0.8 },
      ]}
    >
      {carregando ? (
        <ActivityIndicator size="small" color={principal ? cores.fundo : cores.ouro} />
      ) : (
        <Text
          style={[
            estilos.botaoPequenoTexto,
            principal && estilos.botaoPequenoTextoPrincipal,
            perigo && { color: cores.erro },
          ]}
        >
          {texto}
        </Text>
      )}
    </Pressable>
  );
}

// ---------- avisos (lista curta; o texto completo fica na guia Avisos) ----------
function Avisos({ avisos, carregando, erro, onAbrir }) {
  return (
    <Secao titulo="Avisos da igreja" contador={avisos.length}>
      {carregando && avisos.length === 0 && <ActivityIndicator color={cores.ouro} style={{ marginVertical: 12 }} />}
      {!!erro && <Text style={estilos.erro}>{erro}</Text>}
      {!carregando && !erro && avisos.length === 0 && <Text style={estilos.vazio}>Nenhum aviso por enquanto.</Text>}
      {avisos.map((a) => (
        <Pressable
          key={a.id}
          onPress={() => onAbrir(a.id)}
          style={({ pressed }) => [
            estilos.cartao,
            estilos.avisoLinha,
            a.fixado && estilos.cartaoFixado,
            pressed && { opacity: 0.8 },
          ]}
        >
          {!!a.imagem_url && (
            <Image source={{ uri: urlCompleta(a.imagem_url) }} resizeMode="cover" style={estilos.miniatura} />
          )}
          <View style={{ flex: 1, gap: 6 }}>
            <Text style={estilos.cartaoTitulo} numberOfLines={1}>
              {a.fixado ? '📌 ' : ''}
              {a.titulo}
            </Text>
            <View style={estilos.avisoRodape}>
              <Text style={estilos.cartaoData}>{a.data ? dataCurta(a.data) : ''}</Text>
              <Text style={estilos.verAviso}>ver aviso ›</Text>
            </View>
          </View>
        </Pressable>
      ))}
    </Secao>
  );
}

// ---------- metas ----------
function Metas({ versao }) {
  const [metas, setMetas] = useState([]);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState(null);
  const [criando, setCriando] = useState(false);
  const [confirmarId, setConfirmarId] = useState(null);

  const carregar = useCallback(async () => {
    try {
      setMetas(await listarMetas());
      setErro(null);
    } catch (e) {
      setErro(e.message);
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    carregar();
  }, [carregar, versao]);

  async function marcar(meta) {
    // marcação otimista: muda na tela na hora, e desfaz se der erro
    setMetas((lista) => lista.map((m) => (m.id === meta.id ? { ...m, concluida: !m.concluida } : m)));
    try {
      await editarMeta(meta.id, { concluida: !meta.concluida });
    } catch (e) {
      setErro(e.message);
      carregar();
    }
  }

  async function apagar(id) {
    if (confirmarId !== id) {
      setConfirmarId(id);
      return;
    }
    setConfirmarId(null);
    try {
      await excluirMeta(id);
      carregar();
    } catch (e) {
      setErro(e.message);
    }
  }

  const feitas = metas.filter((m) => m.concluida).length;

  return (
    <Secao
      titulo="Metas de oração"
      contador={metas.length}
      acao={!criando && <BotaoPequeno texto="+ Nova" onPress={() => setCriando(true)} />}
    >
      {metas.length > 0 && (
        <Text style={estilos.legenda}>
          {feitas} de {metas.length} {metas.length === 1 ? 'concluída' : 'concluídas'}
        </Text>
      )}
      {criando && (
        <FormMeta
          onSalvar={async (m) => {
            await criarMeta(m);
            setCriando(false);
            carregar();
          }}
          onCancelar={() => setCriando(false)}
        />
      )}
      {carregando && <ActivityIndicator color={cores.ouro} style={{ marginVertical: 12 }} />}
      {!!erro && <Text style={estilos.erro}>{erro}</Text>}
      {!carregando && metas.length === 0 && !criando && (
        <Text style={estilos.vazio}>
          Crie uma meta de tempo (ex.: 15 min por dia) ou um alvo de oração (ex.: pela saúde da família).
        </Text>
      )}
      {metas.map((m) => (
        <View key={m.id} style={[estilos.cartao, m.concluida && estilos.cartaoFeito]}>
          <View style={estilos.metaLinha}>
            {m.minutos ? (
              <View style={[estilos.bolinha, m.concluida && estilos.caixinhaMarcada]}>
                {m.concluida && <Text style={estilos.check}>✓</Text>}
              </View>
            ) : (
              <Pressable onPress={() => marcar(m)} hitSlop={8}>
                <View style={[estilos.caixinha, m.concluida && estilos.caixinhaMarcada]}>
                  {m.concluida && <Text style={estilos.check}>✓</Text>}
                </View>
              </Pressable>
            )}
            <Text style={[estilos.cartaoTitulo, { flex: 1 }, m.concluida && !m.minutos && estilos.riscado]}>
              {m.titulo}
            </Text>
            <Pressable onPress={() => apagar(m.id)} hitSlop={6}>
              <Text style={estilos.excluir}>{confirmarId === m.id ? 'Confirmar?' : '✕'}</Text>
            </Pressable>
          </View>
          {!!m.minutos && (
            <>
              <View style={estilos.barra}>
                <View
                  style={[
                    estilos.barraCheia,
                    { width: `${m.progresso * 100}%` },
                    m.concluida && { backgroundColor: cores.ok },
                  ]}
                />
              </View>
              <Text style={estilos.legenda}>
                {duracaoCurta(m.feito_segundos)} de {duracaoCurta(m.minutos * 60)} {NOME_PERIODO[m.periodo]}
              </Text>
            </>
          )}
        </View>
      ))}
    </Secao>
  );
}

function FormMeta({ onSalvar, onCancelar }) {
  const [titulo, setTitulo] = useState('');
  const [comTempo, setComTempo] = useState(true);
  const [minutos, setMinutos] = useState('15');
  const [periodo, setPeriodo] = useState('dia');
  const [erro, setErro] = useState(null);
  const [salvando, setSalvando] = useState(false);

  async function enviar() {
    const t = titulo.trim();
    if (!t) {
      setErro('Dê um nome para a meta.');
      return;
    }
    const n = parseInt(minutos, 10);
    if (comTempo && !(n > 0)) {
      setErro('Informe quantos minutos.');
      return;
    }
    setSalvando(true);
    try {
      await onSalvar(comTempo ? { titulo: t, minutos: n, periodo } : { titulo: t });
    } catch (e) {
      setErro(e.message);
      setSalvando(false);
    }
  }

  return (
    <View style={[estilos.cartao, estilos.form]}>
      <View style={estilos.abas}>
        {[
          [true, 'Tempo de oração'],
          [false, 'Alvo de oração'],
        ].map(([valor, rotulo]) => (
          <Pressable
            key={rotulo}
            onPress={() => setComTempo(valor)}
            style={[estilos.aba, comTempo === valor && estilos.abaAtiva]}
          >
            <Text style={[estilos.abaTexto, comTempo === valor && estilos.abaTextoAtivo]}>{rotulo}</Text>
          </Pressable>
        ))}
      </View>
      <TextInput
        value={titulo}
        onChangeText={setTitulo}
        maxLength={120}
        placeholder={comTempo ? 'Nome (ex.: Orar todo dia)' : 'Pelo que orar (ex.: emprego do João)'}
        placeholderTextColor="#7F8AAB"
        style={estilos.campo}
      />
      {comTempo && (
        <View style={estilos.linhaBotoes}>
          <TextInput
            value={minutos}
            onChangeText={(v) => setMinutos(v.replace(/[^0-9]/g, ''))}
            keyboardType="number-pad"
            maxLength={5}
            style={[estilos.campo, { width: 70, marginTop: 0, textAlign: 'center' }]}
          />
          <Text style={estilos.marcarTexto}>min</Text>
          {PERIODOS.map(([valor, rotulo]) => (
            <Pressable
              key={valor}
              onPress={() => setPeriodo(valor)}
              style={[estilos.chip, periodo === valor && estilos.chipAtivo]}
            >
              <Text style={[estilos.chipTexto, periodo === valor && estilos.chipTextoAtivo]}>{rotulo}</Text>
            </Pressable>
          ))}
        </View>
      )}
      {comTempo && (
        <Text style={estilos.legenda}>O progresso é calculado sozinho com as orações que você salva.</Text>
      )}
      {!!erro && <Text style={estilos.erro}>{erro}</Text>}
      <View style={estilos.linhaBotoes}>
        <BotaoPequeno texto="Criar meta" onPress={enviar} principal carregando={salvando} />
        <BotaoPequeno texto="Cancelar" onPress={onCancelar} />
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { padding: 20, paddingTop: 32, gap: 24 },
  secao: { gap: 10 },
  secaoTopo: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  secaoTituloBotao: { flexDirection: 'row', alignItems: 'center', gap: 8, flexShrink: 1 },
  seta: { color: cores.ouro, fontSize: 16, width: 14 },
  secaoTitulo: { color: cores.texto, fontSize: 18, fontWeight: '700' },
  contador: { backgroundColor: cores.ouro, borderRadius: 10, paddingHorizontal: 7, paddingVertical: 1 },
  contadorTexto: { color: cores.fundo, fontSize: 12, fontWeight: '700' },

  cartao: {
    backgroundColor: cores.painel,
    borderRadius: 14,
    padding: 14,
    borderWidth: 1,
    borderColor: cores.borda,
    gap: 6,
  },
  cartaoFixado: { borderColor: cores.ouro },
  cartaoFeito: { borderColor: '#3F7A5A' },
  cartaoTitulo: { color: cores.texto, fontSize: 15, fontWeight: '600' },
  cartaoTexto: { color: cores.suave, fontSize: 14, lineHeight: 20 },
  cartaoData: { color: '#7F8AAB', fontSize: 12 },
  avisoLinha: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  miniatura: { width: 44, height: 44, borderRadius: 8, backgroundColor: cores.fundo },
  avisoRodape: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' },
  verAviso: { color: cores.ouro, fontSize: 12, fontWeight: '600' },
  riscado: { textDecorationLine: 'line-through', color: cores.suave },
  form: { borderColor: cores.ouro },

  campo: {
    marginTop: 4,
    backgroundColor: cores.fundo,
    borderWidth: 1,
    borderColor: cores.borda,
    borderRadius: 10,
    color: cores.texto,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
  },
  linhaBotoes: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 8, marginTop: 6 },
  botaoPequeno: {
    borderWidth: 1,
    borderColor: cores.ouro,
    borderRadius: 10,
    paddingVertical: 6,
    paddingHorizontal: 12,
    minWidth: 64,
    alignItems: 'center',
  },
  botaoPequenoPrincipal: { backgroundColor: cores.ouro },
  botaoPequenoTexto: { color: cores.ouro, fontSize: 13, fontWeight: '600' },
  botaoPequenoTextoPrincipal: { color: cores.fundo },

  marcar: { flexDirection: 'row', alignItems: 'center', gap: 8, marginTop: 4 },
  marcarTexto: { color: cores.suave, fontSize: 14 },
  caixinha: {
    width: 22,
    height: 22,
    borderRadius: 6,
    borderWidth: 2,
    borderColor: cores.ouro,
    alignItems: 'center',
    justifyContent: 'center',
  },
  caixinhaMarcada: { backgroundColor: cores.ouro },
  check: { color: cores.fundo, fontSize: 14, fontWeight: '800', lineHeight: 16 },

  abas: { flexDirection: 'row', backgroundColor: cores.fundo, borderRadius: 10, padding: 3 },
  aba: { flex: 1, paddingVertical: 7, borderRadius: 8, alignItems: 'center' },
  abaAtiva: { backgroundColor: cores.ouro },
  abaTexto: { color: cores.suave, fontWeight: '600', fontSize: 13 },
  abaTextoAtivo: { color: cores.fundo },
  chip: { borderWidth: 1, borderColor: cores.borda, borderRadius: 16, paddingVertical: 5, paddingHorizontal: 10 },
  chipAtivo: { borderColor: cores.ouro, backgroundColor: '#2A3558' },
  chipTexto: { color: cores.suave, fontSize: 13 },
  chipTextoAtivo: { color: cores.ouro, fontWeight: '700' },

  metaLinha: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  bolinha: {
    width: 22,
    height: 22,
    borderRadius: 11,
    borderWidth: 2,
    borderColor: cores.ouro,
    alignItems: 'center',
    justifyContent: 'center',
  },
  barra: { height: 8, backgroundColor: '#2A3558', borderRadius: 4, overflow: 'hidden', marginTop: 4 },
  barraCheia: { height: '100%', backgroundColor: cores.ouro },
  legenda: { color: cores.suave, fontSize: 12 },
  excluir: { color: cores.erro, fontSize: 13, paddingHorizontal: 4 },
  vazio: { color: cores.suave, fontSize: 14, lineHeight: 20 },
  erro: { color: cores.erro, fontSize: 13 },
});
