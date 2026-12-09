import { useEffect, useState } from 'react';
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';

import { pedirCodigoSenha, redefinirSenha } from './api';
import { cores } from './cores';
import Rodape from './Rodape';

const ESPERA_REENVIO = 60; // segundos (o servidor só gera 1 código por minuto)
const MIN_SENHA = 6;

// Recuperar senha em dois passos:
// 1) email -> "Enviar código";  2) código de 6 dígitos + nova senha -> "Trocar senha".
// Deu certo: chama onEntrou(usuario), igual ao login.
export default function TelaRecuperarSenha({ emailInicial = '', onEntrou, onVoltar }) {
  const [passo, setPasso] = useState(1);
  const [email, setEmail] = useState(emailInicial);
  const [codigo, setCodigo] = useState('');
  const [senha, setSenha] = useState('');
  const [confirmacao, setConfirmacao] = useState('');
  const [erro, setErro] = useState(null);
  const [info, setInfo] = useState(null);
  const [enviando, setEnviando] = useState(false);
  const [espera, setEspera] = useState(0); // segundos até poder reenviar

  useEffect(() => {
    if (espera <= 0) return undefined;
    const id = setTimeout(() => setEspera((s) => s - 1), 1000);
    return () => clearTimeout(id);
  }, [espera]);

  async function enviarCodigo() {
    setErro(null);
    const e = email.trim();
    if (!e || !e.includes('@')) {
      setErro('Digite o email da sua conta.');
      return;
    }
    setEnviando(true);
    try {
      const r = await pedirCodigoSenha(e);
      setInfo(`${r.mensagem} Confira também a caixa de spam.`);
      setPasso(2);
      setEspera(ESPERA_REENVIO);
    } catch (err) {
      setErro(primeiraMaiuscula(err.message));
    } finally {
      setEnviando(false);
    }
  }

  async function trocarSenha() {
    setErro(null);
    if (!/^\d{6}$/.test(codigo)) {
      setErro('Digite o código de 6 dígitos que chegou no seu email.');
      return;
    }
    if (senha.length < MIN_SENHA) {
      setErro(`A nova senha precisa ter pelo menos ${MIN_SENHA} caracteres.`);
      return;
    }
    if (senha !== confirmacao) {
      setErro('As senhas não são iguais.');
      return;
    }
    setEnviando(true);
    try {
      const usuario = await redefinirSenha(email.trim(), codigo, senha);
      onEntrou(usuario);
    } catch (err) {
      setErro(primeiraMaiuscula(err.message));
      setEnviando(false);
    }
  }

  function usarOutroEmail() {
    setPasso(1);
    setCodigo('');
    setErro(null);
    setInfo(null);
  }

  return (
    <ScrollView contentContainerStyle={estilos.rolagem} keyboardShouldPersistTaps="handled">
      <View style={estilos.centro}>
        <View style={estilos.coluna}>
          <Text style={estilos.titulo}>Recuperar senha</Text>
          <Text style={estilos.subtitulo}>
            {passo === 1
              ? 'Digite o email da sua conta. Vamos enviar um código de 6 dígitos.'
              : 'Digite o código que chegou no seu email e escolha uma nova senha.'}
          </Text>

          {passo === 1 ? (
            <>
              <TextInput
                value={email}
                onChangeText={setEmail}
                placeholder="Seu email"
                placeholderTextColor="#7F8AAB"
                autoCapitalize="none"
                autoCorrect={false}
                keyboardType="email-address"
                autoComplete="email"
                onSubmitEditing={enviarCodigo}
                style={estilos.campo}
              />
              <BotaoGrande texto="Enviar código" onPress={enviarCodigo} carregando={enviando} />
            </>
          ) : (
            <>
              {!!info && <Text style={[estilos.mensagem, estilos.info]}>{info}</Text>}
              <View style={estilos.emailLinha}>
                <Text style={estilos.emailTexto} numberOfLines={1}>
                  {email.trim()}
                </Text>
                <Pressable onPress={usarOutroEmail} hitSlop={6}>
                  <Text style={estilos.link}>Usar outro email</Text>
                </Pressable>
              </View>
              <TextInput
                value={codigo}
                onChangeText={(v) => setCodigo(v.replace(/\D/g, '').slice(0, 6))}
                placeholder="Código de 6 dígitos"
                placeholderTextColor="#7F8AAB"
                keyboardType="number-pad"
                autoComplete="one-time-code"
                textContentType="oneTimeCode"
                maxLength={6}
                style={[estilos.campo, estilos.campoCodigo]}
              />
              <TextInput
                value={senha}
                onChangeText={setSenha}
                placeholder={`Nova senha (mínimo ${MIN_SENHA} caracteres)`}
                placeholderTextColor="#7F8AAB"
                secureTextEntry
                autoComplete="new-password"
                style={estilos.campo}
              />
              <TextInput
                value={confirmacao}
                onChangeText={setConfirmacao}
                placeholder="Repita a nova senha"
                placeholderTextColor="#7F8AAB"
                secureTextEntry
                autoComplete="new-password"
                onSubmitEditing={trocarSenha}
                style={estilos.campo}
              />
              <BotaoGrande texto="Trocar senha" onPress={trocarSenha} carregando={enviando} />
              <Pressable
                onPress={enviarCodigo}
                disabled={espera > 0 || enviando}
                style={[estilos.linkCaixa, (espera > 0 || enviando) && estilos.desativado]}
              >
                <Text style={estilos.link}>{espera > 0 ? `Reenviar código (${espera}s)` : 'Reenviar código'}</Text>
              </Pressable>
            </>
          )}

          {!!erro && <Text style={[estilos.mensagem, estilos.erro]}>{erro}</Text>}

          <Pressable onPress={onVoltar} style={estilos.linkCaixa}>
            <Text style={estilos.link}>‹ Voltar para entrar</Text>
          </Pressable>
        </View>
      </View>
      <Rodape />
    </ScrollView>
  );
}

function BotaoGrande({ texto, onPress, carregando }) {
  return (
    <Pressable
      onPress={onPress}
      disabled={carregando}
      style={({ pressed }) => [estilos.botao, pressed && { opacity: 0.8 }]}
    >
      {carregando ? <ActivityIndicator color={cores.fundo} /> : <Text style={estilos.botaoTexto}>{texto}</Text>}
    </Pressable>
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
  subtitulo: { color: cores.suave, fontSize: 15, textAlign: 'center', marginTop: 6, marginBottom: 20, lineHeight: 21 },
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
  campoCodigo: { fontSize: 22, letterSpacing: 8, textAlign: 'center', fontVariant: ['tabular-nums'] },
  emailLinha: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12, marginTop: 8 },
  emailTexto: { color: cores.texto, fontSize: 15, fontWeight: '600', flexShrink: 1 },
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
  desativado: { opacity: 0.45 },
  mensagem: { marginTop: 12, fontSize: 14, textAlign: 'center', lineHeight: 20 },
  info: { color: cores.ok, marginTop: 0, marginBottom: 4 },
  erro: { color: cores.erro },
});
