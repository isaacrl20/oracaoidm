import { useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { cadastrar, entrar } from './api';
import { cores } from './cores';
import Rodape from './Rodape';
import TelaRecuperarSenha from './TelaRecuperarSenha';

// Tela de entrar / criar conta. Chama onEntrou(usuario) quando dá certo
// (inclusive depois de recuperar a senha).
export default function TelaEntrar({ onEntrou, aviso }) {
  const [modo, setModo] = useState('entrar'); // 'entrar' | 'cadastrar' | 'recuperar'
  const [email, setEmail] = useState('');
  const [senha, setSenha] = useState('');
  const [confirmacao, setConfirmacao] = useState('');
  const [erro, setErro] = useState(null);
  const [enviando, setEnviando] = useState(false);

  const novo = modo === 'cadastrar';

  async function enviar() {
    setErro(null);
    const e = email.trim();
    if (!e || !senha) {
      setErro('Preencha email e senha.');
      return;
    }
    if (novo && senha.length < 6) {
      setErro('A senha precisa ter pelo menos 6 caracteres.');
      return;
    }
    if (novo && senha !== confirmacao) {
      setErro('As senhas não são iguais.');
      return;
    }
    setEnviando(true);
    try {
      const usuario = novo ? await cadastrar(e, senha) : await entrar(e, senha);
      onEntrou(usuario);
    } catch (err) {
      setErro(primeiraMaiuscula(err.message));
      setEnviando(false);
    }
  }

  function trocarModo(m) {
    setModo(m);
    setErro(null);
    setConfirmacao('');
  }

  if (modo === 'recuperar') {
    return (
      <TelaRecuperarSenha
        emailInicial={email.trim()}
        onEntrou={onEntrou}
        onVoltar={() => trocarModo('entrar')}
      />
    );
  }

  return (
    <ScrollView contentContainerStyle={estilos.rolagem} keyboardShouldPersistTaps="handled">
      <View style={estilos.centro}>
        <View style={estilos.coluna}>
          <Text style={estilos.titulo}>Tempo de Oração</Text>
          <Text style={estilos.subtitulo}>
            {novo ? 'Crie sua conta para guardar suas orações' : 'Entre para ver suas orações'}
          </Text>

          {!!aviso && <Text style={[estilos.mensagem, estilos.aviso]}>{aviso}</Text>}

          <View style={estilos.abas}>
            {[
              ['entrar', 'Entrar'],
              ['cadastrar', 'Criar conta'],
            ].map(([valor, rotulo]) => (
              <Pressable
                key={valor}
                onPress={() => trocarModo(valor)}
                style={[estilos.aba, modo === valor && estilos.abaAtiva]}
              >
                <Text style={[estilos.abaTexto, modo === valor && estilos.abaTextoAtivo]}>{rotulo}</Text>
              </Pressable>
            ))}
          </View>

          <TextInput
            value={email}
            onChangeText={setEmail}
            placeholder="Seu email"
            placeholderTextColor="#7F8AAB"
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="email-address"
            autoComplete="email"
            style={estilos.campo}
          />
          <TextInput
            value={senha}
            onChangeText={setSenha}
            placeholder={novo ? 'Crie uma senha (mínimo 6 caracteres)' : 'Sua senha'}
            placeholderTextColor="#7F8AAB"
            secureTextEntry
            autoComplete={novo ? 'new-password' : 'current-password'}
            onSubmitEditing={novo ? undefined : enviar}
            style={estilos.campo}
          />
          {novo && (
            <TextInput
              value={confirmacao}
              onChangeText={setConfirmacao}
              placeholder="Repita a senha"
              placeholderTextColor="#7F8AAB"
              secureTextEntry
              autoComplete="new-password"
              onSubmitEditing={enviar}
              style={estilos.campo}
            />
          )}

          <Pressable
            onPress={enviar}
            disabled={enviando}
            style={({ pressed }) => [estilos.botao, pressed && { opacity: 0.8 }]}
          >
            {enviando ? (
              <ActivityIndicator color={cores.fundo} />
            ) : (
              <Text style={estilos.botaoTexto}>{novo ? 'Criar conta' : 'Entrar'}</Text>
            )}
          </Pressable>

          {!novo && (
            <Pressable
              onPress={() => {
                setSenha('');
                trocarModo('recuperar');
              }}
              style={estilos.linkCaixa}
            >
              <Text style={estilos.link}>Esqueci minha senha</Text>
            </Pressable>
          )}

          {!!erro && <Text style={[estilos.mensagem, estilos.erro]}>{erro}</Text>}
        </View>
      </View>
      <Rodape />
    </ScrollView>
  );
}

function primeiraMaiuscula(t) {
  return t ? t[0].toUpperCase() + t.slice(1) : t;
}

const estilos = StyleSheet.create({
  rolagem: { flexGrow: 1, paddingTop: 48, paddingBottom: 16, paddingHorizontal: 20, alignItems: 'center' },
  centro: { flex: 1, width: '100%', alignItems: 'center', justifyContent: 'center' },
  coluna: { width: '100%', maxWidth: 420 },
  titulo: { color: cores.texto, fontSize: 32, fontWeight: '700', textAlign: 'center' },
  subtitulo: { color: cores.suave, fontSize: 15, textAlign: 'center', marginTop: 6, marginBottom: 24 },
  abas: { flexDirection: 'row', backgroundColor: cores.painel, borderRadius: 14, padding: 4, marginBottom: 4 },
  aba: { flex: 1, paddingVertical: 10, borderRadius: 10, alignItems: 'center' },
  abaAtiva: { backgroundColor: cores.ouro },
  abaTexto: { color: cores.suave, fontWeight: '600', fontSize: 15 },
  abaTextoAtivo: { color: cores.fundo },
  campo: {
    marginTop: 12,
    backgroundColor: cores.painel,
    borderWidth: 1,
    borderColor: cores.borda,
    borderRadius: 12,
    color: cores.texto,
    paddingHorizontal: 14,
    paddingVertical: 12,
    fontSize: 15,
  },
  botao: {
    marginTop: 20,
    paddingVertical: 14,
    borderRadius: 14,
    alignItems: 'center',
    backgroundColor: cores.ouro,
  },
  botaoTexto: { color: cores.fundo, fontSize: 16, fontWeight: '600' },
  linkCaixa: { alignSelf: 'center', marginTop: 16, paddingVertical: 4 },
  link: { color: cores.ouro, fontSize: 14, fontWeight: '600' },
  mensagem: { marginTop: 12, fontSize: 14, textAlign: 'center' },
  erro: { color: cores.erro },
  aviso: { color: cores.ouro, marginBottom: 12 },
});
