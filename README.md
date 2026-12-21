# Spomierfy — capa do Spotify na telinha do SK80

![Spomierfy](assets/spomierfy.png)

Programa que pega a capa do álbum que está tocando no Spotify e manda direto
para a tela do **Womier / XVX SK80**, sem precisar do driver oficial.

## Prévia

A tela é 160×96. O texto é abreviado com `…` quando não cabe:

**Layout padrão** — capa quadrada:

![Layout padrão com a capa do álbum](docs/layout-capa.png)

**Modo CD** — a capa gira dentro de um disco com furinho central:

![Layout do modo CD](docs/layout-cd.png)

## Estrutura

```
.
├── README.md              # este arquivo
├── LICENSE                # MIT
├── requirements.txt       # dependências Python
├── build.bat              # gera o executável em releases/
├── config.json.example    # exemplo de credenciais (não é usado pelo .exe)
├── assets/                # logo Spomierfy
│   └── spomierfy.png
├── src/                   # código-fonte
│   ├── tray_app.py        # app da bandeja + splash + configurações
│   ├── main.py            # loop: Spotify -> imagem -> tela
│   ├── spotify.py         # OAuth + "currently playing" + download da capa
│   ├── lcd.py             # driver HID da tela
│   ├── layout.py          # monta o frame 160x96 (capa, álbum, música, tempo)
│   ├── cd_anim.py         # animação do "modo CD" (capa girando)
│   └── image_util.py      # conversão para RGB565
├── docs/                  # imagens de exemplo dos dois layouts
├── examples/              # testes que enviam imagens sem precisar do Spotify
└── releases/              # Spomierfy.exe (executável portátil)
```

Não há arquivos de configuração no repositório: credenciais, token OAuth e
última música ficam no registro do Windows (`HKCU\Software\Spomierfy`). Se você
vinha da versão anterior, as configurações são migradas automaticamente de
`HKCU\Software\WomierSpotifyLCD`. O `.gitignore` impede que credenciais, logs e
builds entrem no commit.

## Como usar o executável

1. Baixe/copie `releases/Spomierfy.exe` (é portátil, não instala nada).
2. Crie um app em <https://developer.spotify.com/dashboard> e adicione o
   Redirect URI `http://127.0.0.1:8080/callback`.
3. Abra o app: aparece a logo animada e depois o ícone na bandeja.
4. Clique direito no ícone → **Configurações...** → informe **Client ID** e
   **Client Secret** → **Salvar**. Um navegador abre pra autorizar o Spotify.
5. Pronto: a capa aparece na tela e troca quando você troca de música.

### Menu da bandeja

- **Atualizar agora** — força reenviar a capa atual
- **Configurações...** — janela com design novo, organizada em seções:
  - **Spotify**: Client ID / Client Secret e Redirect URI
  - **Troca de música**: opção de esperar a música estabilizar. O slider de
    segundos **só aparece quando essa opção está ligada**
  - **Modo CD**: opção de ligar. As opções avançadas **só aparecem quando o
    modo está ligado**:
    - **Posições**: 4, 8 ou 12 (múltiplos de 4; cada posição é um ângulo do
      disco)
    - **Sentido de rotação**: Horário ou Anti-horário
    - **Frames extras por posição**: 1 a 20 — gera frames intermediários
      (todos distintos, nunca repetidos), deixando o giro mais suave e lento
    - O tempo por quadro foi removido — o firmware o ignora. A velocidade é
      controlada por posições × frames extras (até 12 frames)
    - O firmware não aceita frames idênticos repetidos; por isso os frames
      extras são ângulos intermediários, como no SK80 Studio
  - **Windows**: iniciar com o Windows
  - Botões **Salvar** e **Ver logs**
- **Fechar**

O log fica em `app.log` ao lado do executável e é limitado a ~1 MB. O app
consulta o Spotify a cada 5 segundos e, se receber `429 Too Many Requests`,
respeita o `Retry-After` e entra em backoff — sem flood de erros no log.

> **Limite do firmware:** animações muito grandes podem travar o teclado.
> Se isso acontecer, desconecte e reconecte o cabo e reduza o número de
> posições ou frames extras (o total é limitado a 12 frames distintos).

A janela de configurações pode ser redimensionada verticalmente — se os
botões **Salvar** e **Ver logs** não aparecerem, arraste a borda inferior
da janela para baixo.

## Rodar do código-fonte

```bat
pip install -r requirements.txt
cd src
python tray_app.py
```

Para testar só a tela, sem Spotify:

```bat
python examples/test_lcd.py
python examples/test_layout.py
python examples/test_cd_anim.py
```

Para gerar o exe novamente:

```bat
build.bat
```

## Protocolo (documentação)

Reverse-engineering do `DeviceDriver.exe` oficial (hooks Frida em
`HidD_SetFeature` / `WriteFile`) e validação byte a byte contra os chunks do
GIF de exemplo:

- Teclado: VID `05AC`, PID `024F` (SONiX)
- Controle: interface 3, usage page `0xFF13` — feature reports de 65 bytes
- Dados: interface 2, usage page `0xFF68` — output reports de 4097 bytes
- Tela: 160×96, RGB565 little-endian (o firmware faz upscale)
- Comandos: `04 18` (BEGIN) → `04 72 01/02` (+ nº de chunks em `h[8]`, que
  vira `buf[9]` no report) → chunks de 4096 bytes → `04 02` (END)
  - `01` = vários frames, `02` = imagem única
- **Obrigatório** após o upload enviar a sequência de SETTINGS:
  `04 18` → `04 17 01 count=1` → pacote `...02 00 02...AA55` → `04 02`.
  Sem isso o teclado para de responder. O byte 8 do pacote é `02` neste
  firmware (o SK80 Studio 1.4.2 usa `01`).
- Payload: `[nº de frames][delay_ms/2 por frame][0xFF até 256] + frames RGB565`

Obrigado ao projeto [sk80-studio](https://github.com/Kinglucas962/sk80-studio),
que documentou a sequência final de SETTINGS em `src/sk80.js`.

## Aviso

Este software mexe direto no firmware do teclado. O projeto
[TheNotary/keyboard_driver_sk80](https://github.com/TheNotary/keyboard_driver_sk80)
documenta que firmware SONiX tem vulnerabilidades e que pacotes errados podem
danificar o dispositivo. O protocolo aqui foi validado contra o driver oficial,
mas use por sua conta e risco. Projeto não oficial, sem vínculo com Womier/XVX.

## Licença

MIT — veja `LICENSE`.
