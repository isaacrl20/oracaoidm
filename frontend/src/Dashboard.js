import { useCallback, useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { buscarDashboard } from './api';
import { cores } from './cores';
import { duracaoCurta } from './formato';
import Rodape from './Rodape';

const ALTURA_GRAFICO = 160;
const MAX_DESLOCAMENTO = 52;
const DIAS_SEMANA = ['Dom', 'Seg', 'Ter', 'Qua', 'Qui', 'Sex', 'Sáb'];

// "2026-12-09" -> "Qua, 09/12"
function diaCurto(aaaammdd) {
  const [a, m, d] = aaaammdd.split('-').map(Number);
  const semana = DIAS_SEMANA[new Date(a, m - 1, d).getDay()];
  return `${semana}, ${String(d).padStart(2, '0')}/${String(m).padStart(2, '0')}`;
}

// Guia "Meu progresso": tempo de oração da própria pessoa, por semana ou por mês.
// - ativo: a guia está aberta (recarrega ao abrir).
// - versao: muda quando uma sessão é salva ou excluída (recarrega).
export default function Dashboard({ ativo, versao }) {
  const [periodo, setPeriodo] = useState('semana'); // 'semana' | 'mes'
  const [deslocamento, setDeslocamento] = useState(0); // 0 = atual, 1 = anterior...
  const [dados, setDados] = useState(null);
  const [carregando, setCarregando] = useState(false);
  const [erro, setErro] = useState(null);
  const [selecionado, setSelecionado] = useState(null); // data do dia tocado no gráfico
  const pedidoAtual = useRef(0); // ignora respostas antigas se a pessoa trocar rápido de período

  const carregar = useCallback(async () => {
    const meu = ++pedidoAtual.current;
    setCarregando(true);
    try {
      const resposta = await buscarDashboard(periodo, deslocamento);
      if (meu !== pedidoAtual.current) return;
      setDados(resposta);
      setErro(null);
    } catch (e) {
      if (meu === pedidoAtual.current) setErro(e.message);
    } finally {
      if (meu === pedidoAtual.current) setCarregando(false);
    }
  }, [periodo, deslocamento]);

  useEffect(() => {
    if (ativo) carregar();
  }, [ativo, versao, carregar]);

  useEffect(() => {
    setSelecionado(null);
  }, [periodo, deslocamento]);

  function trocarPeriodo(novo) {
    if (novo === periodo) return;
    setPeriodo(novo);
    setDeslocamento(0);
  }

  const semana = periodo === 'semana';
  const nomeAnterior = semana
    ? deslocamento === 0 ? 'a semana passada' : 'a semana anterior'
    : deslocamento === 0 ? 'o mês passado' : 'o mês anterior';
  // os dados mostrados são do período pedido? (evita misturar enquanto carrega outro)
  const atual = dados && dados.periodo === periodo && dados.deslocamento === deslocamento ? dados : null;

  return (
    <ScrollView style={{ flex: 1 }} contentContainerStyle={estilos.rolagem}>
      <View style={estilos.coluna}>
        <Text style={estilos.titulo}>Meu progresso</Text>
        <Text style={estilos.subtitulo}>Só você vê o seu tempo de oração.</Text>

        {/* Semana | Mês */}
        <View style={estilos.abas}>
          {[
            ['semana', 'Semana'],
            ['mes', 'Mês'],
          ].map(([valor, rotulo]) => (
            <Pressable
              key={valor}
              onPress={() => trocarPeriodo(valor)}
              style={[estilos.aba, periodo === valor && estilos.abaAtiva]}
            >
              <Text style={[estilos.abaTexto, periodo === valor && estilos.abaTextoAtivo]}>{rotulo}</Text>
            </Pressable>
          ))}
        </View>

        {/* ‹ título › */}
        <View style={estilos.navegacao}>
          <Seta
            texto="‹"
            rotulo={semana ? 'Semana anterior' : 'Mês anterior'}
            desativada={deslocamento >= MAX_DESLOCAMENTO}
            onPress={() => setDeslocamento((d) => Math.min(MAX_DESLOCAMENTO, d + 1))}
          />
          <View style={estilos.periodoCaixa}>
            <Text style={estilos.periodoTitulo} numberOfLines={1}>
              {atual?.titulo ?? '…'}
            </Text>
            {deslocamento === 0 && (
              <Text style={estilos.periodoLegenda}>{semana ? 'esta semana' : 'este mês'}</Text>
            )}
          </View>
          <Seta
            texto="›"
            rotulo={semana ? 'Próxima semana' : 'Próximo mês'}
            desativada={deslocamento === 0}
            onPress={() => setDeslocamento((d) => Math.max(0, d - 1))}
          />
        </View>

        {!!erro && <Text style={estilos.erro}>{erro}</Text>}
        {!atual && carregando && <ActivityIndicator color={cores.ouro} style={{ marginVertical: 24 }} />}

        {atual && (
          <>
            {/* cartões */}
            <View style={estilos.cartoes}>
              <Cartao rotulo="Total no período" valor={duracaoCurta(atual.total_segundos)} />
              <Cartao rotulo="Média por dia" valor={duracaoCurta(atual.media_por_dia_segundos)} />
              <Cartao rotulo="Dias com oração" valor={`${atual.dias_com_oracao} de ${atual.dias.length}`} />
              <Cartao
                rotulo="Melhor dia"
                valor={atual.melhor_dia ? duracaoCurta(atual.melhor_dia.segundos) : '—'}
                detalhe={atual.melhor_dia ? diaCurto(atual.melhor_dia.data) : null}
              />
            </View>
            <Comparacao atual={atual.total_segundos} anterior={atual.periodo_anterior_segundos} nome={nomeAnterior} />

            {/* gráfico */}
            {atual.total_segundos === 0 ? (
              <Text style={estilos.vazio}>Nenhuma oração neste período. Que tal começar hoje?</Text>
            ) : (
              <Grafico
                dados={atual}
                semana={semana}
                selecionado={selecionado}
                onSelecionar={(data) => setSelecionado(selecionado === data ? null : data)}
              />
            )}
          </>
        )}
      </View>
      <Rodape />
    </ScrollView>
  );
}

function Seta({ texto, rotulo, desativada, onPress }) {
  return (
    <Pressable
      onPress={onPress}
      disabled={desativada}
      accessibilityRole="button"
      accessibilityLabel={rotulo}
      hitSlop={6}
      style={({ pressed }) => [estilos.seta, desativada && estilos.desativado, pressed && { opacity: 0.7 }]}
    >
      <Text style={estilos.setaTexto}>{texto}</Text>
    </Pressable>
  );
}

function Cartao({ rotulo, valor, detalhe }) {
  return (
    <View style={estilos.cartao}>
      <Text style={estilos.cartaoValor}>{valor}</Text>
      <Text style={estilos.cartaoRotulo}>
        {rotulo}
        {detalhe ? ` · ${detalhe}` : ''}
      </Text>
    </View>
  );
}

function Comparacao({ atual, anterior, nome }) {
  const diferenca = atual - anterior;
  let texto = `Igual a ${nome}`;
  let cor = cores.suave;
  if (diferenca > 0) {
    texto = `▲ ${duracaoCurta(diferenca)} a mais que ${nome}`;
    cor = cores.ok;
  } else if (diferenca < 0) {
    texto = `▼ ${duracaoCurta(-diferenca)} a menos que ${nome}`;
    cor = cores.erro;
  }
  return (
    <View style={estilos.comparacao}>
      <Text style={[estilos.comparacaoTexto, { color: cor }]}>{texto}</Text>
    </View>
  );
}

function Grafico({ dados, semana, selecionado, onSelecionar }) {
  const maior = Math.max(...dados.dias.map((d) => d.segundos), 1);
  const ultimo = dados.dias.length;
  const rotulosMes = new Set([1, 5, 10, 15, 20, 25, ultimo]);
  const dia = dados.dias.find((d) => d.data === selecionado);

  return (
    <View style={estilos.grafico}>
      <Text style={estilos.graficoInfo}>
        {dia
          ? `${diaCurto(dia.data)}: ${duracaoCurta(dia.segundos)}` +
            (dia.sessoes ? ` (${dia.sessoes} ${dia.sessoes === 1 ? 'sessão' : 'sessões'})` : '')
          : 'Toque numa barra para ver o tempo do dia.'}
      </Text>
      <View style={[estilos.barras, !semana && estilos.barrasMes]}>
        {dados.dias.map((d, i) => {
          const hoje = d.data === dados.hoje;
          const marcado = d.data === selecionado;
          const altura = d.segundos > 0 ? Math.max(3, (d.segundos / maior) * ALTURA_GRAFICO) : 0;
          const rotulo = semana || rotulosMes.has(i + 1) ? d.rotulo : '';
          return (
            <Pressable
              key={d.data}
              onPress={() => onSelecionar(d.data)}
              accessibilityRole="button"
              accessibilityLabel={`${diaCurto(d.data)}: ${duracaoCurta(d.segundos)}`}
              style={estilos.colunaBarra}
            >
              <View style={estilos.trilho}>
                <View
                  style={[
                    estilos.barra,
                    semana ? estilos.barraSemana : estilos.barraMes,
                    { height: altura },
                    hoje && estilos.barraHoje,
                    marcado && estilos.barraMarcada,
                  ]}
                />
              </View>
              <Text
                style={[estilos.rotulo, !semana && estilos.rotuloMes, (hoje || marcado) && estilos.rotuloHoje]}
                numberOfLines={1}
              >
                {rotulo}
              </Text>
            </Pressable>
          );
        })}
      </View>
      {dados.deslocamento === 0 && (
        <View style={estilos.legenda}>
          <View style={[estilos.legendaCor, estilos.barraHoje]} />
          <Text style={estilos.legendaTexto}>hoje</Text>
        </View>
      )}
    </View>
  );
}

const estilos = StyleSheet.create({
  rolagem: { flexGrow: 1, paddingTop: 24, paddingBottom: 16, paddingHorizontal: 20, alignItems: 'center' },
  coluna: { width: '100%', maxWidth: 680, gap: 14 },
  titulo: { color: cores.texto, fontSize: 26, fontWeight: '700' },
  subtitulo: { color: cores.suave, fontSize: 14, marginTop: -8 },

  abas: { flexDirection: 'row', backgroundColor: cores.painel, borderRadius: 14, padding: 4 },
  aba: { flex: 1, paddingVertical: 10, borderRadius: 10, alignItems: 'center' },
  abaAtiva: { backgroundColor: cores.ouro },
  abaTexto: { color: cores.suave, fontWeight: '600', fontSize: 15 },
  abaTextoAtivo: { color: cores.fundo },

  navegacao: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  seta: {
    width: 44,
    height: 44,
    borderRadius: 22,
    borderWidth: 1,
    borderColor: cores.ouro,
    alignItems: 'center',
    justifyContent: 'center',
  },
  setaTexto: { color: cores.ouro, fontSize: 26, lineHeight: 28, fontWeight: '600' },
  desativado: { opacity: 0.3 },
  periodoCaixa: { flex: 1, alignItems: 'center' },
  periodoTitulo: { color: cores.texto, fontSize: 17, fontWeight: '700' },
  periodoLegenda: { color: cores.suave, fontSize: 12, marginTop: 2 },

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

  comparacao: {
    backgroundColor: cores.painel,
    borderRadius: 12,
    paddingVertical: 10,
    paddingHorizontal: 14,
    borderWidth: 1,
    borderColor: cores.borda,
  },
  comparacaoTexto: { fontSize: 14, fontWeight: '600', textAlign: 'center' },

  grafico: {
    backgroundColor: cores.painel,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: cores.borda,
    gap: 12,
  },
  graficoInfo: { color: cores.texto, fontSize: 14, textAlign: 'center', minHeight: 20 },
  barras: { flexDirection: 'row', alignItems: 'flex-end', gap: 8 },
  barrasMes: { gap: 2 },
  colunaBarra: { flex: 1, alignItems: 'center', minWidth: 0 },
  trilho: { height: ALTURA_GRAFICO, width: '100%', justifyContent: 'flex-end', alignItems: 'center' },
  barra: { backgroundColor: cores.ouro, opacity: 0.55, borderTopLeftRadius: 4, borderTopRightRadius: 4 },
  barraSemana: { width: '70%', maxWidth: 40 },
  barraMes: { width: '80%', maxWidth: 12, borderTopLeftRadius: 2, borderTopRightRadius: 2 },
  barraHoje: { opacity: 1, backgroundColor: cores.ouro },
  barraMarcada: { opacity: 1, backgroundColor: cores.texto },
  rotulo: { color: cores.suave, fontSize: 12, marginTop: 6, height: 18, lineHeight: 18 }, // altura fixa: barras alinhadas mesmo sem rótulo
  rotuloMes: { fontSize: 10 },
  rotuloHoje: { color: cores.ouro, fontWeight: '700' },
  legenda: { flexDirection: 'row', alignItems: 'center', gap: 6, alignSelf: 'center' },
  legendaCor: { width: 10, height: 10, borderRadius: 2 },
  legendaTexto: { color: cores.suave, fontSize: 12 },

  vazio: { color: cores.suave, fontSize: 15, lineHeight: 22, textAlign: 'center', marginTop: 8 },
  erro: { color: cores.erro, fontSize: 14 },
});
