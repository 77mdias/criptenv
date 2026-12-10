# CriptEnv: prompts de imagem para a landing (Nano Banana)

## A história (um objeto, um mundo, do caos ao cofre)

Todas as imagens mostram o mesmo mundo: um segredo nasce como luz solta, é selado no seu
computador e vira um monólito opaco que viaja pela rede sem nunca abrir. Assim o motion
"continua" de uma seção para a outra.

| # | Seção da landing (arquivo) | Cena | Interação de hoje |
|---|---|---|---|
| 1 | Hero (`page.tsx` `#hero`) | O segredo: um fragmento de luz no escuro | entrada GSAP + cena 3D Three.js (`hero-scene.tsx`) |
| 2 | Problem → Vault (`problem-to-vault-section.tsx`) | Caos de `.env` → selagem → monólito | **scroll**: GSAP ScrollTrigger (fragmentos entram, linha preenche, porta do cofre fecha) |
| 3 | How it works (fundo, `#how-it-works`) | A rede: terminal → API → CI, só monólitos viajam | reveal no scroll; imagem fica sob overlay de 94% |
| 4 | Security (`security-scrollytelling.tsx`) | 4 camadas do cofre, a câmera entra no monólito | **scroll**: seção fixa (pin + scrub) no desktop, 4 imagens 16:10 |
| 5 | CTA (fundo, `#cta`) | O cofre em repouso ao amanhecer: fim da história | reveal; imagem a 45% de opacidade + overlay de 86% |

As seções Features, Access, Platform preview (prints reais do app) e Pricing não pedem imagem gerada.

## Como usar no Nano Banana

1. **Gere a âncora primeiro** (prompt 0). Escolha a melhor e anexe-a como referência em todos os outros prompts.
2. **Cole o bloco STYLE** no fim de cada prompt (o Nano Banana não lembra de uma geração para outra).
3. **Peça a proporção no texto** (16:9, 9:16, 16:10). Gere a versão mobile 9:16 separada, não recorte.
4. **Motion**: há duas técnicas, e cada prompt diz qual serve.
   - **Camadas (parallax)**: gere fundo, objeto isolado e partículas em imagens separadas; o GSAP move cada camada numa velocidade.
   - **Quadro inicial + final**: gere os dois com a mesma câmera, passe para um modelo de vídeo com "first/last frame" (Veo, Kling), exporte ~40–80 frames em WebP e faça o scroll avançar os frames. O projeto já tem 40 frames antigos em `public/images/frames-card/`, então o padrão é conhecido.
5. **Tema claro**: o site tem modo claro e escuro. Depois de aprovar a versão escura, use o prompt de edição "LIGHT" no fim deste arquivo.

---

## STYLE (cole no fim de todo prompt)

```
Style: premium cinematic product render, photoreal 3D, quiet and precise. Strict monochrome
palette: near-black #0A0A0B, graphite, smoked glass, off-white #F5F5F5. The ONLY color is a
thin lime-green signal light (#A3E635) used sparingly as a "sealed" indicator. Materials:
brushed dark graphite, frosted and smoked glass, fine engraved lines, soft volumetric haze.
Lighting: single soft key light from top-left, deep shadows, subtle rim light, gentle film
grain. Shallow depth of field, 50mm lens feel. Generous negative space for UI text.
Absolutely NO text, letters, numbers, code, logos, UI, watermarks. NO padlocks, NO hooded
hackers, NO Matrix rain, NO blue cyber neon, NO circuit-board clichés, NO people's faces.
```

---

## 0. Âncora de estilo (gere primeiro)

```
A single sealed monolith floating in a dark void: a tall rectangular block of smoked glass
over a brushed graphite core, about the proportions of a phone standing upright. A hairline
lime-green seam of light runs around its middle, as if it was just sealed. Faint dust
particles in a soft light beam. Centered, eye level, 16:9.
[STYLE]
```

---

## 1. Hero: "o segredo"

> Técnica: camadas. A cena 3D do hero já existe; use estas imagens como fundo atrás dela,
> como poster enquanto o Three.js carrega, ou como substituta no mobile.

**1A. Fundo (plate)**, 16:9 e outra em 9:16
```
Empty dark atmospheric space, deep near-black gradient with a soft pool of haze on the right
third of the frame, extremely subtle volumetric light rays from the top-left, faint floating
dust. Nothing else in the scene: this is a background plate for layering. Left half kept
very dark and clean for a headline. 16:9.
[STYLE]
```

**1B. Objeto isolado**: o segredo antes de ser selado, 1:1
```
A small fractured shard of glowing off-white light, like a crystal splinter made of light,
with thin glass fragments orbiting it loosely. Isolated on a pure flat #0A0A0B background
with no floor and no shadow on the ground, so it can be cut out. Centered, slight 3/4 view.
1:1.
[STYLE]
```

**1C. Partículas de primeiro plano**, 16:9
```
Out-of-focus foreground particles only: a few large blurred glass flakes and bokeh specks
drifting across the frame, on a pure black background (for screen blend mode). No subject.
16:9.
[STYLE]
```

---

## 2. Problem → Vault: "do caos ao cofre"

> Técnica: quadro inicial + final (2A → 2C). 2B é o meio, para o vídeo passar pelo ponto
> certo. **Mesma câmera nos três**: anexe a 2A como referência ao gerar a 2B e a 2C e
> escreva "keep the exact same camera angle, framing and lighting".

**2A. Início: o caos**, 16:9
```
Dozens of thin floating glass cards scattered chaotically in a dark space at different depths
and angles, like loose sticky notes made of frosted glass. Each card glows faintly from
within with an uneven warm-white light, as if exposed and unprotected. Some cards are tilted,
some overlap, a few are cracked. Center of the frame is empty. Wide shot, eye level, static
camera. 16:9.
[STYLE]
```

**2B. Meio: a selagem**, 16:9
```
Same scene, same camera angle, framing and lighting as the reference image. The floating
glass cards are now being pulled into the center along curved streams of soft light,
lining up in an orderly spiral. As each card reaches the center it loses its glow and turns
opaque graphite. A thin lime-green line of light traces the spiral. 16:9.
[STYLE]
```

**2C. Fim: o cofre selado**, 16:9
```
Same scene, same camera angle, framing and lighting as the reference image. All the cards are
gone: in the center stands one solid sealed monolith of smoked glass over a graphite core,
with a single hairline lime-green seam glowing around its middle. The space around it is calm
and empty, a few dust particles settle. 16:9.
[STYLE]
```

> Prompt de vídeo (Veo/Kling, 5–6 s, first frame = 2A, last frame = 2C):
> `Static camera. The scattered glass cards drift, then are pulled in an orderly spiral to the center, each turning opaque graphite, and fuse into one sealed monolith; a lime-green seam lights up at the end. Slow, smooth, no camera movement.`

---

## 3. How it works: "a rede" (fundo)

> Técnica: camadas ou imagem única. Fica sob overlay de 94%, então precisa de contraste
> baixo e formas grandes, sem detalhe fino que vire ruído.

```
A minimal wide landscape of three distant elements on a dark reflective floor, connected by
thin straight rails of light: on the left a small open laptop glowing softly, in the center a
tall dark server monolith, on the right a low row of rack modules. Tiny opaque graphite
blocks with lime-green seams travel along the rails between them. Low contrast, lots of
empty dark space, elements small in frame. Wide panoramic, 16:9.
[STYLE]
```

---

## 4. Security: as quatro camadas (16:10)

> Substitui as 4 imagens de `src/assets/images/` usadas em `securityTopics`.
> Técnica: a câmera "entra" no monólito de imagem em imagem; com o pin + scrub atual, dá para
> fazer zoom/parallax por imagem ou gerar pares inicial/final por tópico.
> Regras de composição: proporção 16:10; deixe o **canto superior direito vazio** (lá entra o
> selo `256` / `0` / `local` / `MIT`) e o **terço de baixo escuro** (tem degradê preto por cima).

**4A. AES-GCM: "a casca autenticada"**
```
Extreme close-up of the surface of the sealed glass monolith: inside the smoked glass, a
dense lattice of hundreds of ultra-thin parallel layers, like a precise crystalline structure,
catching the light. Along one edge a hairline lime-green seam, like an authentication tag.
Subject in the upper-left two thirds, top-right corner empty dark space, bottom third falls
into darkness. 16:10.
[STYLE]
```

**4B. Zero-Knowledge: "o servidor olha e não vê"**
```
View from inside a dark server room looking into the monolith through a narrow slit: behind
the glass there is only uniform opaque graphite texture and soft noise, nothing readable,
nothing recognizable. Rows of server racks blurred in the foreground with tiny dim status
lights. Mood: an observer who sees only an opaque surface. Top-right corner empty, bottom
third dark. 16:10.
[STYLE]
```

**4C. Client-side: "a chave nasce no seu computador"**
```
A pair of hands (no face visible) cupping a small glowing glass key made of light, held just
above the keyboard of an open laptop on a dark desk at night. The key's light is
reflected on the keys and the hands. Feeling: local, private, personal. Subject left of
center, top-right corner empty, bottom third dark. 16:10.
[STYLE]
```

**4D. Open source + auditoria: "a corrente transparente"**
```
A long row of clear glass blocks receding into the distance in a straight line, each block
linked to the next by a thin lime-green thread of light, forming a chain. Inside each block a
faint engraved pattern (abstract, no readable characters). The near blocks are sharp, the far
ones fade into haze. Low camera angle. Top-right corner empty, bottom third dark. 16:10.
[STYLE]
```

---

## 5. CTA: "o cofre em repouso" (fundo, fim da história)

> Fica a 45% de opacidade sob overlay de 86%: formas grandes, leitura por silhueta.

```
The same sealed monolith standing alone on a wide calm reflective plane at dawn, a soft pale
light rising on the horizon behind it, long gentle reflection, mist close to the ground. Its
lime-green seam glows steadily. Mood: calm, done, safe. Monolith placed on the right third,
left two thirds open sky and mist. Wide, 16:9.
[STYLE]
```

---

## LIGHT: versão para o tema claro (edição)

Anexe a imagem aprovada e use:
```
Edit this image: keep the exact same composition, objects, camera and lighting direction.
Change the environment to a bright minimal studio: background #FFFFFF to #FAFAFA, soft
diffuse daylight, light gray shadows. Objects stay smoked glass and graphite; keep the
lime-green seam. No text.
```

## Checklist antes de publicar

- [ ] Nada de texto ou "código" falso na imagem (o Nano Banana às vezes insere; regere).
- [ ] Mãos (4C): confira dedos; gere várias variações.
- [ ] 2A/2B/2C com câmera idêntica (sobreponha a 50% para checar).
- [ ] Exportar em WebP; fundos de seção ≤ 300 KB.
- [ ] Revisar termos de uso das imagens geradas e a marca d'água SynthID do Google.
