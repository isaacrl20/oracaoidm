import { useCallback, useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { criarPedido, excluirPedido, listarPedidos, orarPeloPedido } from './api';
import { cores } from './cores';
import { dataHora } from './formato';
import { BotaoPequeno } from './PainelLateral';
import Rodape from './Rodape';

const MAX_PEDIDO = 500;

// Pedidos de oração: mural com os pedidos de todas as pessoas.
// Quem publica pode ficar anônimo; os outros marcam "Estou orando".
export default function PedidosOracao() {
  const [texto, setTexto] = useState('');
  const [anonimo, setAnonimo] = useState(false);
  const [publicando, setPublicando] = useState(false);
  const [erroForm, setErroForm] = useState(null);

  const [pedidos, setPedidos] = useState([]);
  const [carregando, setCarregando] = useState(true);
  const [erro, setErro] = useState(null);
  const [filtro, setFiltro] = useState('todos'); // 'todos' | 'meus'
  const [confirmarId, setConfirmarId] = useState(null);
  const [ocupados, setOcupados] = useState({}); // ids com "Estou orando" em andamento

  const carregar = useCallback(async () => {
    setCarregando(true);
    try {
      setPedidos(await listarPedidos());
      setErro(null);
    } catch (e) {
      setErro(e.message);
    } finally {
      setCarregando(false);
    }
  }, []);

  useEffect(() => {
    carregar();
  }, [carregar]);

  async function publicar() {
    const t = texto.trim();
    if (!t) {
      setErroForm('Escreva o seu pedido.');
      return;
    }
    setPublicando(true);
    try {
      const novo = await criarPedido(t, anonimo);
      setPedidos((lista) => [novo, ...lista]);
      setTexto('');
      setAnonimo(false);
      setErroForm(null);
    } catch (e) {
      setErroForm(e.message);
    } finally {
      setPublicando(false);
    }
  }

  async function orar(id) {
    if (ocupados[id]) return;
    setOcupados((o) => ({ ...o, [id]: true }));
    try {
      const atualizado = await orarPeloPedido(id);
      setPedidos((lista) => lista.map((p) => (p.id === id ? atualizado : p)));
    } catch (e) {
      setErro(e.message);
    } finally {
      setOcupados((o) => ({ ...o, [id]: false }));
    }
  }

  async function apagar(id) {
    if (confirmarId !== id) {
      setConfirmarId(id);
      return;
    }
    setConfirmarId(null);
    try {
      await excluirPedido(id);
      setPedidos((lista) => lista.filter((p) => p.id !== id));
    } catch (e) {
      setErro(e.message);
    }
  }

  const visiveis = filtro === 'meus' ? pedidos.filter((p) => p.meu) : pedidos;

  return (
    <ScrollView style={{ flex: 1 }} contentContainerStyle={estilos.rolagem} keyboardShouldPersistTaps="handled">
      <View style={estilos.coluna}>
        {/* novo pedido */}
        <View style={[estilos.cartao, estilos.form]}>
          <Text style={estilos.formTitulo}>Compartilhe um pedido de oração</Text>
          <TextInput
            value={texto}
            onChangeText={setTexto}
            maxLength={MAX_PEDIDO}
            multiline
            placeholder="Ex.: Orem pela recuperação do meu pai, que passa por uma cirurgia na sexta."
            placeholderTextColor="#7F8AAB"
            style={estilos.campo}
          />
          <Text style={estilos.contadorTexto}>
            {texto.length}/{MAX_PEDIDO}
          </Text>
          <Pressable onPress={() => setAnonimo(!anonimo)} style={estilos.marcar}>
            <View style={[estilos.caixinha, anonimo && estilos.caixinhaMarcada]}>
              {anonimo && <Text style={estilos.check}>✓</Text>}
            </View>
            <Text style={estilos.marcarTexto}>Publicar como anônimo</Text>
          </Pressable>
          {!!erroForm && <Text style={estilos.erro}>{erroForm}</Text>}
          <View style={estilos.linhaBotoes}>
            <BotaoPequeno texto="Publicar pedido" principal onPress={publicar} carregando={publicando} />
          </View>
        </View>

        {/* mural */}
        <View style={estilos.muralTopo}>
          <Text style={estilos.secao}>Mural de pedidos</Text>
          <Pressable onPress={carregar} hitSlop={6}>
            <Text style={estilos.atualizar}>↻ Atualizar</Text>
          </Pressable>
        </View>
        <View style={estilos.abas}>
          {[
            ['todos', 'Todos'],
            ['meus', 'Meus'],
          ].map(([valor, rotulo]) => (
            <Pressable
              key={valor}
              onPress={() => setFiltro(valor)}
              style={[estilos.aba, filtro === valor && estilos.abaAtiva]}
            >
              <Text style={[estilos.abaTexto, filtro === valor && estilos.abaTextoAtivo]}>{rotulo}</Text>
            </Pressable>
          ))}
        </View>

        {carregando && pedidos.length === 0 && <ActivityIndicator color={cores.ouro} style={{ marginVertical: 16 }} />}
        {!!erro && <Text style={estilos.erro}>{erro}</Text>}
        {!carregando && visiveis.length === 0 && (
          <Text style={estilos.vazio}>
            {filtro === 'meus' ? 'Você ainda não publicou nenhum pedido.' : 'Nenhum pedido ainda. Seja o primeiro a compartilhar.'}
          </Text>
        )}

        {visiveis.map((p) => (
          <View key={p.id} style={[estilos.cartao, p.eu_orando && estilos.cartaoOrando]}>
            <Text style={estilos.pedidoTexto}>{p.texto}</Text>
            <Text style={estilos.pedidoInfo}>
              {p.autor}
              {p.meu ? ' (você)' : ''}  ·  {dataHora(p.criado_em)}
            </Text>
            <View style={estilos.linhaBotoes}>
              <Pressable
                onPress={() => orar(p.id)}
                disabled={!!ocupados[p.id]}
                style={({ pressed }) => [
                  estilos.orar,
                  p.eu_orando && estilos.orarAtivo,
                  pressed && { opacity: 0.8 },
                ]}
              >
                <Text style={[estilos.orarTexto, p.eu_orando && estilos.orarTextoAtivo]}>
                  {p.eu_orando ? `🙏 Orando · ${p.orando}` : '🙏 Estou orando'}
                </Text>
              </Pressable>
              {!p.eu_orando && p.orando > 0 && (
                <Text style={estilos.orandoContagem}>
                  {p.orando} {p.orando === 1 ? 'pessoa orando' : 'pessoas orando'}
                </Text>
              )}
              <View style={{ flex: 1 }} />
              {p.pode_apagar && (
                <Pressable onPress={() => apagar(p.id)} hitSlop={6}>
                  <Text style={estilos.excluir}>{confirmarId === p.id ? 'Confirmar exclusão?' : 'Excluir'}</Text>
                </Pressable>
              )}
            </View>
          </View>
        ))}
      </View>
      <Rodape />
    </ScrollView>
  );
}

const estilos = StyleSheet.create({
  rolagem: { flexGrow: 1, paddingTop: 8, paddingBottom: 16, paddingHorizontal: 20, alignItems: 'center' },
  coluna: { width: '100%', maxWidth: 560, gap: 10 },

  cartao: {
    backgroundColor: cores.painel,
    borderRadius: 16,
    padding: 16,
    borderWidth: 1,
    borderColor: cores.borda,
    gap: 8,
  },
  cartaoOrando: { borderColor: cores.ouro },
  form: { borderColor: cores.ouro, marginTop: 10 },
  formTitulo: { color: cores.texto, fontSize: 16, fontWeight: '700' },
  campo: {
    backgroundColor: cores.fundo,
    borderWidth: 1,
    borderColor: cores.borda,
    borderRadius: 10,
    color: cores.texto,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 15,
    minHeight: 90,
    textAlignVertical: 'top',
  },
  contadorTexto: { color: '#7F8AAB', fontSize: 12, textAlign: 'right' },
  marcar: { flexDirection: 'row', alignItems: 'center', gap: 8, alignSelf: 'flex-start' },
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
  linhaBotoes: { flexDirection: 'row', flexWrap: 'wrap', alignItems: 'center', gap: 10 },

  muralTopo: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: 22 },
  secao: { color: cores.texto, fontSize: 20, fontWeight: '700' },
  atualizar: { color: cores.ouro, fontSize: 13, fontWeight: '600' },
  abas: { flexDirection: 'row', backgroundColor: cores.painel, borderRadius: 12, padding: 3, alignSelf: 'flex-start' },
  aba: { paddingVertical: 7, paddingHorizontal: 18, borderRadius: 9, alignItems: 'center' },
  abaAtiva: { backgroundColor: cores.ouro },
  abaTexto: { color: cores.suave, fontWeight: '600', fontSize: 13 },
  abaTextoAtivo: { color: cores.fundo },

  pedidoTexto: { color: cores.texto, fontSize: 15, lineHeight: 22 },
  pedidoInfo: { color: '#7F8AAB', fontSize: 12 },
  orar: { borderWidth: 1, borderColor: cores.ouro, borderRadius: 18, paddingVertical: 6, paddingHorizontal: 14 },
  orarAtivo: { backgroundColor: cores.ouro },
  orarTexto: { color: cores.ouro, fontSize: 13, fontWeight: '600' },
  orarTextoAtivo: { color: cores.fundo },
  orandoContagem: { color: cores.suave, fontSize: 12 },
  excluir: { color: cores.erro, fontSize: 13 },

  vazio: { color: cores.suave, fontSize: 14, lineHeight: 20 },
  erro: { color: cores.erro, fontSize: 13 },
});
