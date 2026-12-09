import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, Vibration, View } from 'react-native';

import { buscarResumo, excluirSessao, listarSessoes, salvarSessao } from './api';
import { cores } from './cores';
import { dataHora, duracaoCurta, relogio } from './formato';
import Rodape from './Rodape';

const METAS_MIN = [5, 10, 15, 30];

// Cronômetro de oração, resumo "Sua constância" e histórico.
// onEstado(estado): avisa quando muda (parado | rodando | pausado | concluido).
// onSessoesMudaram(): avisa quando uma sessão é salva ou excluída (para recalcular as metas).
export default function TempoOracao({ onEstado, onSessoesMudaram }) {
  // ---------- cronômetro ----------
  const [modo, setModo] = useState('livre'); // 'livre' ou 'meta'
  const [metaMin, setMetaMin] = useState(10);
  const [estado, setEstado] = useState('parado'); // parado | rodando | pausado | concluido
  const [inicioRodada, setInicioRodada] = useState(null); // quando apertou Iniciar/Continuar
  const [acumuladoMs, setAcumuladoMs] = useState(0); // tempo das rodadas anteriores
  const [inicioSessao, setInicioSessao] = useState(null); // data/hora do primeiro Iniciar
  const [agora, setAgora] = useState(Date.now());
  const [intencao, setIntencao] = useState('');

  // ---------- dados do servidor ----------
  const [sessoes, setSessoes] = useState([]);
  const [resumo, setResumo] = useState(null);
  const [carregando, setCarregando] = useState(true);
  const [salvando, setSalvando] = useState(false);
  const [mensagem, setMensagem] = useState(null); // { tipo: 'ok' | 'erro', texto }
  const [confirmarId, setConfirmarId] = useState(null);

  const metaMs = metaMin * 60 * 1000;
  const decorridoMs = acumuladoMs + (estado === 'rodando' ? agora - inicioRodada : 0);
  const restanteMs = Math.max(0, metaMs - decorridoMs);
  const progresso = modo === 'meta' ? Math.min(1, decorridoMs / metaMs) : 0;

  useEffect(() => {
    onEstado?.(estado);
  }, [estado, onEstado]);

  // atualiza a tela 4x por segundo enquanto roda
  // (o tempo é calculado pelo relógio, então não "atrasa" se a aba ficar em segundo plano)
  useEffect(() => {
    if (estado !== 'rodando') return undefined;
    const id = setInterval(() => setAgora(Date.now()), 250);
    return () => clearInterval(id);
  }, [estado]);

  // no modo meta, para sozinho quando o tempo acaba
  useEffect(() => {
    if (modo === 'meta' && estado === 'rodando' && decorridoMs >= metaMs) {
      setAcumuladoMs(metaMs);
      setEstado('concluido');
      try {
        Vibration.vibrate([0, 400, 200, 400]);
      } catch {
        // alguns navegadores não vibram
      }
    }
  }, [modo, estado, decorridoMs, metaMs]);

  const carregar = useCallback(async () => {
    try {
      const [lista, res] = await Promise.all([listarSessoes(), buscarResumo()]);
      setSessoes(lista);
      setResumo(res);
    } catch (e) {
      setMensagem({ tipo: 'erro', texto: e.message });
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    carregar();
  }, [carregar]);

  // ---------- ações ----------
  function iniciar() {
    const t = Date.now();
    setMensagem(null);
    setInicioSessao(new Date(t).toISOString());
    setAcumuladoMs(0);
    setInicioRodada(t);
    setAgora(t);
    setEstado('rodando');
  }

  function pausar() {
    setAcumuladoMs((a) => a + (Date.now() - inicioRodada));
    setEstado('pausado');
  }

  function continuar() {
    const t = Date.now();
    setInicioRodada(t);
    setAgora(t);
    setEstado('rodando');
  }

  function zerar() {
    setEstado('parado');
    setAcumuladoMs(0);
    setInicioRodada(null);
    setInicioSessao(null);
    setMensagem(null);
  }

  async function concluir() {
    // congela o tempo antes de salvar
    const total = estado === 'rodando' ? acumuladoMs + (Date.now() - inicioRodada) : acumuladoMs;
    if (estado === 'rodando') {
      setAcumuladoMs(total);
      setEstado('pausado');
    }
    const segundos = Math.round(total / 1000);
    if (segundos < 1) {
      setMensagem({ tipo: 'erro', texto: 'Ore pelo menos 1 segundo antes de salvar.' });
      return;
    }

    setSalvando(true);
    try {
      await salvarSessao({
        duracao_segundos: segundos,
        modo,
        meta_segundos: modo === 'meta' ? metaMin * 60 : null,
        intencao: intencao.trim(),
        inicio: inicioSessao,
      });
      zerar();
      setIntencao('');
      setMensagem({ tipo: 'ok', texto: `Sessão salva: ${duracaoCurta(segundos)} de oração.` });
      carregar();
      onSessoesMudaram?.();
    } catch (e) {
      // o tempo fica guardado na tela para tentar de novo
      setMensagem({ tipo: 'erro', texto: e.message });
    } finally {
      setSalvando(false);
    }
  }

  async function excluir(id) {
    if (confirmarId !== id) {
      setConfirmarId(id);
      return;
    }
    setConfirmarId(null);
    try {
      await excluirSessao(id);
      carregar();
      onSessoesMudaram?.();
    } catch (e) {
      setMensagem({ tipo: 'erro', texto: e.message });
    }
  }

  // ---------- tela ----------
  const travado = estado !== 'parado';
  const rotulos = {
    parado: 'Pronto para começar',
    rodando: 'Em oração…',
    pausado: 'Pausado',
    concluido: 'Meta alcançada. Amém!',
  };

  return (
    <ScrollView style={{ flex: 1 }} contentContainerStyle={estilos.rolagem}>
      <View style={estilos.coluna}>
        {/* modo */}
        <View style={estilos.abas}>
          {[
            ['livre', 'Livre'],
            ['meta', 'Com meta'],
          ].map(([valor, rotulo]) => (
            <Pressable
              key={valor}
              disabled={travado}
              onPress={() => setModo(valor)}
              style={[estilos.aba, modo === valor && estilos.abaAtiva, travado && estilos.desativado]}
            >
              <Text style={[estilos.abaTexto, modo === valor && estilos.abaTextoAtivo]}>{rotulo}</Text>
            </Pressable>
          ))}
        </View>

        {modo === 'meta' && (
          <View style={estilos.metas}>
            {METAS_MIN.map((m) => (
              <Pressable
                key={m}
                disabled={travado}
                onPress={() => setMetaMin(m)}
                style={[estilos.metaBotao, metaMin === m && estilos.metaAtiva, travado && estilos.desativado]}
              >
                <Text style={[estilos.metaTexto, metaMin === m && estilos.metaTextoAtivo]}>{m} min</Text>
              </Pressable>
            ))}
          </View>
        )}

        {/* relógio */}
        <View style={estilos.relogioCaixa}>
          <Text style={estilos.estado}>{rotulos[estado]}</Text>
          <Text style={estilos.relogio}>{relogio(modo === 'meta' ? restanteMs / 1000 : decorridoMs / 1000)}</Text>
          {modo === 'meta' && (
            <>
              <View style={estilos.barra}>
                <View style={[estilos.barraCheia, { width: `${progresso * 100}%` }]} />
              </View>
              <Text style={estilos.legenda}>
                {relogio(decorridoMs / 1000)} de {metaMin} min
              </Text>
            </>
          )}
        </View>

        <TextInput
          value={intencao}
          onChangeText={setIntencao}
          maxLength={200}
          placeholder="Intenção (opcional): família, gratidão, um pedido…"
          placeholderTextColor="#7F8AAB"
          style={estilos.campo}
        />

        {/* botões */}
        <View style={estilos.botoes}>
          {estado === 'parado' && <Botao texto="Iniciar" onPress={iniciar} principal />}
          {estado === 'rodando' && <Botao texto="Pausar" onPress={pausar} principal />}
          {estado === 'pausado' && <Botao texto="Continuar" onPress={continuar} principal />}
          {(estado === 'rodando' || estado === 'pausado') && (
            <Botao texto="Concluir e salvar" onPress={concluir} carregando={salvando} />
          )}
          {estado === 'concluido' && <Botao texto="Salvar sessão" onPress={concluir} principal carregando={salvando} />}
          {(estado === 'pausado' || estado === 'concluido') && <Botao texto="Zerar" onPress={zerar} discreto />}
        </View>

        {mensagem && (
          <Text style={[estilos.mensagem, mensagem.tipo === 'erro' ? estilos.erro : estilos.ok]}>{mensagem.texto}</Text>
        )}

        {/* resumo */}
        <Text style={estilos.secao}>Sua constância</Text>
        {carregando ? (
          <ActivityIndicator color={cores.ouro} style={{ marginVertical: 16 }} />
        ) : (
          <View style={estilos.cartoes}>
            <Cartao rotulo="Hoje" valor={duracaoCurta(resumo?.hoje_segundos ?? 0)} />
            <Cartao rotulo="Últimos 7 dias" valor={duracaoCurta(resumo?.semana_segundos ?? 0)} />
            <Cartao
              rotulo="Sequência"
              valor={`${resumo?.sequencia_dias ?? 0} ${resumo?.sequencia_dias === 1 ? 'dia' : 'dias'}`}
            />
            <Cartao
              rotulo={`Total (${resumo?.total_sessoes ?? 0} ${resumo?.total_sessoes === 1 ? 'sessão' : 'sessões'})`}
              valor={duracaoCurta(resumo?.total_segundos ?? 0)}
            />
          </View>
        )}

        {/* histórico */}
        <Text style={estilos.secao}>Histórico</Text>
        {!carregando && sessoes.length === 0 && (
          <Text style={estilos.vazio}>Nenhuma sessão salva ainda. Que tal começar agora?</Text>
        )}
        {sessoes.map((s) => (
          <View key={s.id} style={estilos.item}>
            <View style={{ flex: 1 }}>
              <Text style={estilos.itemTitulo}>
                {duracaoCurta(s.duracao_segundos)}
                <Text style={estilos.itemModo}>
                  {s.modo === 'meta' ? `  ·  meta de ${duracaoCurta(s.meta_segundos)}` : '  ·  livre'}
                </Text>
              </Text>
              <Text style={estilos.itemData}>{dataHora(s.inicio)}</Text>
              {!!s.intencao && <Text style={estilos.itemIntencao}>{s.intencao}</Text>}
            </View>
            <Pressable onPress={() => excluir(s.id)} style={estilos.excluir}>
              <Text style={estilos.excluirTexto}>{confirmarId === s.id ? 'Confirmar?' : 'Excluir'}</Text>
            </Pressable>
          </View>
        ))}
      </View>
      <Rodape />
    </ScrollView>
  );
}

function Botao({ texto, onPress, principal, discreto, carregando }) {
  return (
    <Pressable
      onPress={onPress}
      disabled={carregando}
      style={({ pressed }) => [
        estilos.botao,
        principal && estilos.botaoPrincipal,
        discreto && estilos.botaoDiscreto,
        pressed && { opacity: 0.8 },
      ]}
    >
      {carregando ? (
        <ActivityIndicator color={principal ? cores.fundo : cores.texto} />
      ) : (
        <Text style={[estilos.botaoTexto, principal && estilos.botaoTextoPrincipal]}>{texto}</Text>
      )}
    </Pressable>
  );
}

function Cartao({ rotulo, valor }) {
  return (
    <View style={estilos.cartao}>
      <Text style={estilos.cartaoValor}>{valor}</Text>
      <Text style={estilos.cartaoRotulo}>{rotulo}</Text>
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { flexGrow: 1, paddingTop: 8, paddingBottom: 16, paddingHorizontal: 20, alignItems: 'center' },
  coluna: { width: '100%', maxWidth: 560 },

  abas: { flexDirection: 'row', backgroundColor: cores.painel, borderRadius: 14, padding: 4 },
  aba: { flex: 1, paddingVertical: 10, borderRadius: 10, alignItems: 'center' },
  abaAtiva: { backgroundColor: cores.ouro },
  abaTexto: { color: cores.suave, fontWeight: '600', fontSize: 15 },
  abaTextoAtivo: { color: cores.fundo },

  metas: { flexDirection: 'row', justifyContent: 'center', gap: 8, marginTop: 12 },
  metaBotao: { borderWidth: 1, borderColor: cores.borda, borderRadius: 20, paddingVertical: 6, paddingHorizontal: 14 },
  metaAtiva: { borderColor: cores.ouro, backgroundColor: '#2A3558' },
  metaTexto: { color: cores.suave, fontSize: 14 },
  metaTextoAtivo: { color: cores.ouro, fontWeight: '700' },
  desativado: { opacity: 0.45 },

  relogioCaixa: {
    backgroundColor: cores.painel,
    borderRadius: 24,
    paddingVertical: 32,
    paddingHorizontal: 24,
    alignItems: 'center',
    marginTop: 20,
    borderWidth: 1,
    borderColor: cores.borda,
  },
  estado: { color: cores.ouro, fontSize: 15, fontWeight: '600', letterSpacing: 1 },
  relogio: { color: cores.texto, fontSize: 72, fontWeight: '200', fontVariant: ['tabular-nums'], marginVertical: 8 },
  barra: { width: '100%', height: 8, backgroundColor: '#2A3558', borderRadius: 4, overflow: 'hidden', marginTop: 8 },
  barraCheia: { height: '100%', backgroundColor: cores.ouro },
  legenda: { color: cores.suave, fontSize: 13, marginTop: 8 },

  campo: {
    marginTop: 16,
    backgroundColor: cores.painel,
    borderWidth: 1,
    borderColor: cores.borda,
    borderRadius: 12,
    color: cores.texto,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
  },

  botoes: { flexDirection: 'row', flexWrap: 'wrap', gap: 10, marginTop: 16 },
  botao: {
    flexGrow: 1,
    minWidth: 120,
    paddingVertical: 14,
    borderRadius: 14,
    alignItems: 'center',
    borderWidth: 1,
    borderColor: cores.ouro,
  },
  botaoPrincipal: { backgroundColor: cores.ouro },
  botaoDiscreto: { borderColor: cores.borda },
  botaoTexto: { color: cores.texto, fontSize: 16, fontWeight: '600' },
  botaoTextoPrincipal: { color: cores.fundo },

  mensagem: { marginTop: 12, fontSize: 14, textAlign: 'center' },
  erro: { color: cores.erro },
  ok: { color: cores.ok },

  secao: { color: cores.texto, fontSize: 20, fontWeight: '700', marginTop: 32, marginBottom: 12 },
  cartoes: { flexDirection: 'row', flexWrap: 'wrap', gap: 10 },
  cartao: {
    flexGrow: 1,
    flexBasis: '45%',
    backgroundColor: cores.painel,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: cores.borda,
  },
  cartaoValor: { color: cores.ouro, fontSize: 22, fontWeight: '700' },
  cartaoRotulo: { color: cores.suave, fontSize: 13, marginTop: 4 },

  vazio: { color: cores.suave, fontSize: 14 },
  item: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: cores.painel,
    borderRadius: 14,
    padding: 14,
    marginBottom: 8,
    borderWidth: 1,
    borderColor: cores.borda,
  },
  itemTitulo: { color: cores.texto, fontSize: 16, fontWeight: '600' },
  itemModo: { color: cores.suave, fontWeight: '400', fontSize: 13 },
  itemData: { color: cores.suave, fontSize: 13, marginTop: 2 },
  itemIntencao: { color: cores.texto, fontSize: 14, marginTop: 6, fontStyle: 'italic' },
  excluir: { paddingVertical: 6, paddingHorizontal: 10 },
  excluirTexto: { color: cores.erro, fontSize: 13 },
});
