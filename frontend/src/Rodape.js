import { StyleSheet, Text, View } from 'react-native';

import { cores } from './cores';

// Créditos no fim da rolagem de cada página (não fica fixo na tela).
// Use como último item de um ScrollView cujo contentContainerStyle tenha flexGrow: 1:
// em páginas curtas ele desce até o fim da tela; nas longas, aparece só no final.
export default function Rodape() {
  const ano = new Date().getFullYear();
  return (
    <View style={estilos.caixa}>
      <View style={estilos.rodape}>
        <Text style={estilos.texto}>Tempo de Oração · © {ano}</Text>
        <Text style={estilos.texto}>
          Criado por <Text style={estilos.destaque}>Isaac Rodrigues Loureiro</Text> ·{' '}
          <Text style={estilos.destaque}>izaccode</Text>
        </Text>
      </View>
    </View>
  );
}

const estilos = StyleSheet.create({
  caixa: { marginTop: 'auto', paddingTop: 40, width: '100%', alignItems: 'center' },
  rodape: {
    width: '100%',
    maxWidth: 560,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: cores.borda,
    paddingTop: 14,
    paddingBottom: 8,
    alignItems: 'center',
    gap: 4,
  },
  texto: { color: '#7F8AAB', fontSize: 12, textAlign: 'center' },
  destaque: { color: cores.ouro, fontWeight: '600' },
});
