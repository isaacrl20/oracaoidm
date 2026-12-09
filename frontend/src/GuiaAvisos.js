import { useEffect, useRef, useState } from 'react';
import { ActivityIndicator, Image, Modal, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';

import { urlCompleta } from './api';
import { cores } from './cores';
import { dataCurta } from './formato';
import { BotaoPequeno } from './PainelLateral';
import Rodape from './Rodape';

const TEMPO_DESTAQUE = 2500; // ms

// Guia "Avisos": lista completa dos avisos da igreja (só leitura).
// Os avisos vêm do arquivo avisos/avisos.json do servidor; quem edita é o administrador.
// - avisos / carregando / erro: a lista carregada no App.
// - onAtualizar(): pede ao App para buscar a lista de novo.
// - destaque: { id, vez } — quando muda, rola até o aviso e o destaca por alguns segundos.
export default function GuiaAvisos({ avisos, carregando, erro, onAtualizar, destaque }) {
  const [destacadoId, setDestacadoId] = useState(null);
  const [imagemAberta, setImagemAberta] = useState(null); // url da imagem em tela cheia
  const rolagem = useRef(null);
  const posicoes = useRef({}); // id do aviso -> y dentro da rolagem

  useEffect(() => {
    if (!destaque) return undefined;
    setDestacadoId(destaque.id);
    // espera a guia aparecer (ela estava com display: 'none') para medir e rolar;
    // rola de novo um pouco depois, caso a medida ainda não tivesse chegado
    const rolar = () => {
      const y = posicoes.current[destaque.id];
      if (y !== undefined) rolagem.current?.scrollTo({ y: Math.max(0, y - 12), animated: true });
    };
    const timers = [setTimeout(rolar, 60), setTimeout(rolar, 350)];
    timers.push(setTimeout(() => setDestacadoId(null), TEMPO_DESTAQUE));
    return () => timers.forEach(clearTimeout);
  }, [destaque]);

  return (
    <>
      <ScrollView ref={rolagem} style={{ flex: 1 }} contentContainerStyle={estilos.rolagem}>
        {/* os avisos ficam direto dentro da rolagem, para o onLayout dar a posição certa */}
        <View style={[estilos.coluna, estilos.topo]}>
          <Text style={estilos.titulo}>Avisos da igreja</Text>
          <BotaoPequeno texto="↻ Atualizar" onPress={onAtualizar} carregando={carregando && avisos.length > 0} />
        </View>

        {carregando && avisos.length === 0 && <ActivityIndicator color={cores.ouro} style={{ marginVertical: 16 }} />}
        {!!erro && <Text style={[estilos.coluna, estilos.erro]}>{erro}</Text>}
        {!carregando && !erro && avisos.length === 0 && (
          <Text style={[estilos.coluna, estilos.vazio]}>Nenhum aviso por enquanto.</Text>
        )}

        {avisos.map((a) => (
          <View
            key={a.id}
            style={estilos.coluna}
            onLayout={(e) => {
              posicoes.current[a.id] = e.nativeEvent.layout.y;
            }}
          >
            <View
              style={[
                estilos.cartao,
                a.fixado && estilos.cartaoFixado,
                destacadoId === a.id && estilos.cartaoDestacado,
              ]}
            >
              {!!a.imagem_url && (
                <Pressable
                  onPress={() => setImagemAberta(urlCompleta(a.imagem_url))}
                  accessibilityRole="imagebutton"
                  accessibilityLabel={`Ver imagem: ${a.titulo}`}
                >
                  <Image source={{ uri: urlCompleta(a.imagem_url) }} resizeMode="cover" style={estilos.imagem} />
                </Pressable>
              )}
              <View style={estilos.cartaoCorpo}>
                {a.fixado && <Text style={estilos.etiqueta}>📌 FIXADO</Text>}
                <Text style={estilos.cartaoTitulo}>{a.titulo}</Text>
                {!!a.texto && <Text style={estilos.cartaoTexto}>{a.texto}</Text>}
                {!!a.data && <Text style={estilos.cartaoData}>{dataCurta(a.data)}</Text>}
              </View>
            </View>
          </View>
        ))}
        <Rodape />
      </ScrollView>

      {/* imagem inteira, sobre um fundo escuro */}
      <Modal visible={!!imagemAberta} transparent animationType="fade" onRequestClose={() => setImagemAberta(null)}>
        <View style={estilos.modalFundo}>
          {!!imagemAberta && (
            <Image source={{ uri: imagemAberta }} resizeMode="contain" style={estilos.modalImagem} />
          )}
          <Pressable onPress={() => setImagemAberta(null)} style={estilos.fechar}>
            <Text style={estilos.fecharTexto}>Fechar</Text>
          </Pressable>
        </View>
      </Modal>
    </>
  );
}

const estilos = StyleSheet.create({
  rolagem: { flexGrow: 1, paddingTop: 24, paddingBottom: 16, paddingHorizontal: 20, alignItems: 'center', gap: 12 },
  coluna: { width: '100%', maxWidth: 680 },
  topo: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginBottom: 4 },
  titulo: { color: cores.texto, fontSize: 26, fontWeight: '700' },

  cartao: {
    backgroundColor: cores.painel,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: cores.borda,
    overflow: 'hidden',
  },
  cartaoFixado: { borderColor: cores.ouro },
  cartaoDestacado: { borderColor: cores.ouro, borderWidth: 3 },
  imagem: { width: '100%', aspectRatio: 16 / 9, borderTopLeftRadius: 14, borderTopRightRadius: 14 },
  cartaoCorpo: { padding: 18, gap: 8 },
  etiqueta: { color: cores.ouro, fontSize: 11, fontWeight: '800', letterSpacing: 1 },
  cartaoTitulo: { color: cores.texto, fontSize: 18, fontWeight: '700' },
  cartaoTexto: { color: cores.texto, fontSize: 15, lineHeight: 22 },
  cartaoData: { color: '#7F8AAB', fontSize: 12 },

  modalFundo: {
    flex: 1,
    backgroundColor: 'rgba(5, 8, 20, 0.94)',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 16,
    gap: 16,
  },
  modalImagem: { width: '100%', flex: 1 },
  fechar: { borderWidth: 1, borderColor: cores.ouro, borderRadius: 12, paddingVertical: 10, paddingHorizontal: 28 },
  fecharTexto: { color: cores.ouro, fontSize: 15, fontWeight: '700' },

  vazio: { color: cores.suave, fontSize: 15, lineHeight: 22 },
  erro: { color: cores.erro, fontSize: 14 },
});
