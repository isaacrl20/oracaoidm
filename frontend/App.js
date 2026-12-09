import { useCallback, useEffect, useState } from 'react';
import { StatusBar } from 'expo-status-bar';
import {
  ActivityIndicator,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  useWindowDimensions,
  View,
} from 'react-native';

import { atualizarConta, carregarLogin, listarAvisos, quandoLoginExpirar, sair } from './src/api';
import { cores } from './src/cores';
import Dashboard from './src/Dashboard';
import GuiaAvisos from './src/GuiaAvisos';
import PainelLateral from './src/PainelLateral';
import PedidosOracao from './src/PedidosOracao';
import TelaEntrar from './src/TelaEntrar';
import TempoOracao from './src/TempoOracao';

const LARGURA_PAINEL = 960; // a partir desta largura, a barra lateral fica fixa à esquerda
const FUNDO_GUIAS = '#0000'; // barra de guias, um tom mais escuro que o conteúdo

// Decide qual tela mostrar: entrar/criar conta, ou o app da pessoa logada.
export default function App() {
  const [usuario, setUsuario] = useState(null);
  const [verificando, setVerificando] = useState(true);
  const [aviso, setAviso] = useState(null);

  useEffect(() => {
    carregarLogin().then((u) => {
      setUsuario(u);
      setVerificando(false);
      // confere no servidor se a conta é administradora (logins antigos não sabem)
      if (u) atualizarConta().then(setUsuario).catch(() => {});
    });
    quandoLoginExpirar((motivo) => {
      setUsuario(null);
      setAviso(motivo ? motivo[0].toUpperCase() + motivo.slice(1) + '.' : 'Entre de novo.');
    });
  }, []);

  async function deslogar() {
    await sair();
    setAviso(null);
    setUsuario(null);
  }

  return (
    <View style={estilos.fundo}>
      <StatusBar style="light" />
      {verificando ? (
        <ActivityIndicator color={cores.ouro} style={{ flex: 1 }} />
      ) : usuario ? (
        // key: ao trocar de conta, a tela começa do zero
        <TelaPrincipal key={usuario.id} usuario={usuario} onSair={deslogar} />
      ) : (
        <TelaEntrar
          aviso={aviso}
          onEntrou={(u) => {
            setAviso(null);
            setUsuario(u);
          }}
        />
      )}
    </View>
  );
}

// Barra de guias no topo + barra lateral (PC) + conteúdo da guia.
// Todas as guias ficam montadas e só são escondidas, para o cronômetro não parar.
function TelaPrincipal({ usuario, onSair }) {
  const { width } = useWindowDimensions();
  const largo = width >= LARGURA_PAINEL; // PC: barra lateral | celular: guia "Metas"

  const [guia, setGuia] = useState('oracao'); // 'avisos' | 'oracao' | 'progresso' | 'metas'
  const guiaAtiva = largo && guia === 'metas' ? 'oracao' : guia; // no PC as metas ficam na lateral
  const [estadoCronometro, setEstadoCronometro] = useState('parado');
  const [versaoMetas, setVersaoMetas] = useState(0); // muda ao salvar/excluir sessão (metas e progresso)
  const [destaque, setDestaque] = useState(null); // { id, vez }: aviso aberto pela lateral

  // ---------- avisos (compartilhados entre a lateral e a guia Avisos; vêm da pasta avisos/) ----------
  const [avisos, setAvisos] = useState([]);
  const [carregandoAvisos, setCarregandoAvisos] = useState(true);
  const [erroAvisos, setErroAvisos] = useState(null);

  const carregarAvisos = useCallback(async () => {
    setCarregandoAvisos(true);
    try {
      setAvisos(await listarAvisos());
      setErroAvisos(null);
    } catch (e) {
      setErroAvisos(e.message);
    } finally {
      setCarregandoAvisos(false);
    }
  }, []);

  useEffect(() => {
    carregarAvisos();
  }, [carregarAvisos]);

  const sessoesMudaram = useCallback(() => setVersaoMetas((v) => v + 1), []);

  function abrirGuia(nova) {
    if (nova === 'avisos') carregarAvisos(); // traz avisos novos ao abrir a guia
    setGuia(nova);
  }

  function abrirAviso(id) {
    setGuia('avisos');
    setDestaque({ id, vez: Date.now() });
  }

  const travado = estadoCronometro !== 'parado'; // não deixa sair com oração em andamento
  const guias = [
    ['avisos', '📢 Avisos'],
    ['oracao', '🙏 Oração'],
    ['progresso', '📊 Meu progresso'],
    ...(largo ? [] : [['metas', '🎯 Metas']]),
  ];

  const painel = (
    <PainelLateral
      avisos={avisos}
      carregandoAvisos={carregandoAvisos}
      erroAvisos={erroAvisos}
      onAbrirAviso={abrirAviso}
      versao={versaoMetas}
    />
  );
  const mostrar = (nome) => (guiaAtiva === nome ? estilos.guiaConteudo : estilos.escondido);

  return (
    <View style={{ flex: 1 }}>
      {/* barra de guias */}
      <View style={estilos.barraGuias}>
        {/* no celular as guias rolam para o lado, para caberem junto com o email e o Sair */}
        <ScrollView
          horizontal
          showsHorizontalScrollIndicator={false}
          style={largo ? estilos.guiasFixas : estilos.guiasRolagem}
          contentContainerStyle={estilos.guias}
        >
          {guias.map(([valor, rotulo]) => {
            const ativa = guiaAtiva === valor;
            return (
              <Pressable
                key={valor}
                onPress={() => abrirGuia(valor)}
                style={({ hovered }) => [
                  estilos.guia,
                  !largo && estilos.guiaCompacta,
                  ativa ? estilos.guiaAtiva : hovered && estilos.guiaHover,
                ]}
              >
                <Text style={[estilos.guiaTexto, ativa && estilos.guiaTextoAtivo]} numberOfLines={1}>
                  {rotulo}
                </Text>
                {valor === 'avisos' && avisos.length > 0 && (
                  <View style={estilos.selo}>
                    <Text style={estilos.seloTexto}>{avisos.length}</Text>
                  </View>
                )}
                {valor === 'oracao' && estadoCronometro === 'rodando' && <View style={estilos.bolinhaVerde} />}
              </Pressable>
            );
          })}
        </ScrollView>
        <View style={[estilos.conta, !largo && estilos.contaCompacta]}>
          <Text style={estilos.contaEmail} numberOfLines={1}>
            {usuario.email}
            {usuario.admin ? ' (admin)' : ''}
          </Text>
          <Pressable onPress={onSair} disabled={travado} style={travado && estilos.desativado}>
            <Text style={estilos.contaSair}>Sair</Text>
          </Pressable>
        </View>
      </View>

      {/* corpo: barra lateral (PC) + guia ativa */}
      <View style={estilos.corpo}>
        {largo && <View style={estilos.lateral}>{painel}</View>}
        <View style={{ flex: 1 }}>
          <View style={mostrar('avisos')}>
            <GuiaAvisos
              avisos={avisos}
              carregando={carregandoAvisos}
              erro={erroAvisos}
              onAtualizar={carregarAvisos}
              destaque={destaque}
            />
          </View>
          <View style={mostrar('oracao')}>
            <GuiaOracao onEstado={setEstadoCronometro} onSessoesMudaram={sessoesMudaram} />
          </View>
          <View style={mostrar('progresso')}>
            <Dashboard ativo={guiaAtiva === 'progresso'} versao={versaoMetas} />
          </View>
          {!largo && <View style={mostrar('metas')}>{painel}</View>}
        </View>
      </View>
    </View>
  );
}

// Guia "Oração": seletor no topo entre os pedidos de oração e o cronômetro.
function GuiaOracao({ onEstado, onSessoesMudaram }) {
  const [parte, setParte] = useState('pedidos'); // 'pedidos' | 'tempo'
  return (
    <View style={{ flex: 1 }}>
      <View style={estilos.seletorCaixa}>
        <View style={estilos.seletor}>
          {[
            ['pedidos', 'Pedidos de oração'],
            ['tempo', 'Tempo de oração'],
          ].map(([valor, rotulo]) => (
            <Pressable
              key={valor}
              onPress={() => setParte(valor)}
              style={[estilos.seletorItem, parte === valor && estilos.seletorAtivo]}
            >
              <Text style={[estilos.seletorTexto, parte === valor && estilos.seletorTextoAtivo]}>{rotulo}</Text>
            </Pressable>
          ))}
        </View>
      </View>
      {/* as duas partes ficam montadas: o cronômetro segue contando enquanto você lê os pedidos */}
      <View style={parte === 'pedidos' ? estilos.guiaConteudo : estilos.escondido}>
        <PedidosOracao />
      </View>
      <View style={parte === 'tempo' ? estilos.guiaConteudo : estilos.escondido}>
        <TempoOracao onEstado={onEstado} onSessoesMudaram={onSessoesMudaram} />
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  fundo: { flex: 1, backgroundColor: cores.fundo },

  barraGuias: {
    flexDirection: 'row',
    alignItems: 'flex-end',
    backgroundColor: FUNDO_GUIAS,
    paddingTop: Platform.OS === 'web' ? 8 : 40,
    paddingHorizontal: 8,
    gap: 8,
  },
  guias: { flexDirection: 'row', alignItems: 'flex-end', gap: 2 },
  guiasFixas: { flexGrow: 0, flexShrink: 0 },
  guiasRolagem: { flexGrow: 0, flexShrink: 1 },
  guia: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingVertical: 9,
    paddingHorizontal: 14,
    borderTopLeftRadius: 10,
    borderTopRightRadius: 10,
    minWidth: 92,
    justifyContent: 'center',
  },
  guiaCompacta: { paddingHorizontal: 9, minWidth: 0, gap: 4 },
  guiaAtiva: { backgroundColor: cores.fundo },
  guiaHover: { backgroundColor: '#0000' },
  guiaTexto: { color: cores.suave, fontSize: 14, fontWeight: '600' },
  guiaTextoAtivo: { color: cores.texto },
  selo: { backgroundColor: cores.ouro, borderRadius: 9, minWidth: 18, paddingHorizontal: 5, alignItems: 'center' },
  seloTexto: { color: cores.fundo, fontSize: 11, fontWeight: '800', lineHeight: 16 },
  bolinhaVerde: { width: 8, height: 8, borderRadius: 4, backgroundColor: cores.ok },

  conta: {
    flex: 1,
    flexDirection: 'row',
    justifyContent: 'flex-end',
    alignItems: 'center',
    alignSelf: 'center',
    gap: 12,
    paddingHorizontal: 8,
    minWidth: 0,
  },
  contaCompacta: { flex: 0, flexShrink: 0, maxWidth: '40%', gap: 8, paddingHorizontal: 4 },
  contaEmail: { color: cores.suave, fontSize: 13, flexShrink: 1 },
  contaSair: { color: cores.ouro, fontSize: 14, fontWeight: '600' },
  desativado: { opacity: 0.45 },

  corpo: { flex: 1, flexDirection: 'row' },
  lateral: { width: 320, borderRightWidth: 1, borderRightColor: cores.borda, backgroundColor: '#0000' },
  guiaConteudo: { flex: 1 },
  escondido: { display: 'none' },

  seletorCaixa: { paddingHorizontal: 20, paddingTop: 20, paddingBottom: 12, alignItems: 'center' },
  seletor: {
    flexDirection: 'row',
    width: '100%',
    maxWidth: 560,
    backgroundColor: cores.painel,
    borderRadius: 14,
    padding: 4,
    borderWidth: 1,
    borderColor: cores.borda,
  },
  seletorItem: { flex: 1, paddingVertical: 10, borderRadius: 10, alignItems: 'center' },
  seletorAtivo: { backgroundColor: cores.ouro },
  seletorTexto: { color: cores.suave, fontWeight: '700', fontSize: 15 },
  seletorTextoAtivo: { color: cores.fundo },
});
