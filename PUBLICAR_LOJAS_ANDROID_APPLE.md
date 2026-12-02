# Guia Oficial — Como Publicar o App MeuBarbeiro.com na Google Play (Android) e App Store (Apple)

Este projeto já está **100% estruturado** em duas camadas para que você comece a distribuir o aplicativo **hoje** e publique nas lojas oficiais com o menor esforço possível.

---

## 1. Instalação Imediata Hoje (PWA — Android & iPhone, Custo Zero)
Assim que o site estiver em HTTPS (link de demonstração ou Render.com):
- **Android (Chrome):** o usuário toca no botão **"Baixar App"** (ou no banner inferior **"Instalar"**) → o ícone dourado do **MeuBarbeiro** vai direto para a tela inicial e abre em **tela cheia sem barra do navegador**.
- **iPhone (Safari):** o usuário toca em **Compartilhar (⬆️) → Adicionar à Tela de Início (➕)** → o app aparece com ícone oficial na tela do iPhone.

---

## 2. Publicar o Servidor 24h na Nuvem (Obrigatório para Lojas)
1. Acesse https://render.com e faça login com sua conta **GitHub (`Sracm`)**.
2. Clique em **New + → Blueprint** e selecione o repositório `Sracm/meu-barbeiro-com`.
3. O Render lerá automaticamente o arquivo `render.yaml` e criará sua URL fixa gratuita (ex.: `https://meu-barbeiro-com.onrender.com`).

---

## 3. Gerar o APK Android Sem Instalar Nada no PC (1 Clique no GitHub!)
1. Abra o repositório no GitHub: https://github.com/Sracm/meu-barbeiro-com/actions
2. Selecione o workflow **"Build Android APK (MeuBarbeiro App)"**.
3. Clique em **Run workflow**, informe a URL fixa do Render e aguarde ~3 minutos.
4. Baixe o arquivo **`MeuBarbeiro-Android-APK`** (`app-debug.apk`) pronto para instalar em qualquer celular Android!

### Publicação Oficial na Google Play Store
- Crie sua conta em https://play.google.com/console (taxa única de US$ 25).
- Na pasta `mobile_app/`, rode `npm install && npx cap add android && npx cap open android` no **Android Studio** para gerar o pacote assinado `.aab` (`Build → Generate Signed App Bundle / APK`) e enviar para revisão da Google Play.

---

## 4. Publicação Oficial na Apple App Store (iPhone / iPad)
- Crie sua conta no **Apple Developer Program** (US$ 99/ano) em https://developer.apple.com.
- Na pasta `mobile_app/`, com um Mac (ou serviço em nuvem como **Codemagic** / **MacinCloud** / **GitHub Actions macOS**):
  ```bash
  cd mobile_app
  npm install
  npx cap add ios
  npx cap open ios
  ```
- No **Xcode**, selecione sua equipe Apple Developer, aplique o ícone `static/img/icon-512.png` no AppIcon e clique em **Product → Archive → Distribute App → App Store Connect**.
