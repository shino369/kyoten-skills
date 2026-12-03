# Drama-3-Japanese captions and inline tags

Tags come from the training data of
[Aratako/Drama-3-Japanese](https://huggingface.co/Aratako/Drama-3-Japanese/blob/main/TAG_LIST.md)
and were annotated automatically, so their effect varies and not all were tested one by one. That
list also has a separate NSFW section. Write tags in square brackets where the effect should start.

## Caption examples (start of text, with `--voice none`)

| Character              | Caption                                                                                      |
| ---------------------- | -------------------------------------------------------------------------------------------- |
| Sweet, cute anime girl | `[若い女の子の、甘くてかわいいアニメ声。近い距離感で、やわらかく親しげに話している。]`       |
| Whispered ASMR         | `[声帯をほとんど鳴らさず、すぐ耳元で息だけの小さな囁き声で話す若い女性。吐息が強く混じる。]` |
| Cheerful and energetic | `[明るく元気な若い女の子の声。少し高めのトーンで、ハキハキと楽しそうに話している。]`         |
| Teasing, cheeky        | `[少し生意気でいたずらっぽい女の子の声。からかうように、楽しそうに話している。]`             |
| Calm older sister      | `[落ち着いた大人の女性。優しく包み込むように、ゆっくり話している。]`                         |
| Sleepy                 | `[眠そうでぼんやりした女の子の声。ゆっくり、気だるげに話している。]`                         |

A caption of many traits may come out differently with some seeds; a voice file gives the same
voice every time.

## Tags by use

**Closeness and whisper (ASMR):** `[耳元で]` `[囁き]` `[吐息]` `[息多めに]` `[息遣い]`
`[リップノイズ]` `[唾液の音]` `[息を吸う音]` `[息を吐く音]` `[か細い声で]` `[独り言のように]`

**Sweet and affectionate:** `[甘えた声で]` `[甘えるように]` `[甘えて]` `[優しく]` `[うっとりと]`
`[誘うように]` `[照れながら]` `[恥ずかしそうに]` `[嬉しそうに]` `[満足げに]` `[安堵して]`

**Teasing and attitude:** `[からかうように]` `[挑発するように]` `[得意げに]` `[呆れたように]`
`[拗ねたように]` `[拗ねて]` `[不満げに]` `[皮肉っぽく]` `[鼻で笑う]` `[冷たく]`

**Laughter:** `[くすくす笑い]` `[含み笑い]` `[笑い]` `[笑いながら]` `[笑い声]` `[高笑い]`
`[甲高い笑い声]`

**Sleep:** `[あくび]` `[眠そうに]` `[気だるげに]` `[寝息]` `[寝言]`

**Emotion:** `[明るく]` `[楽しげに]` `[喜びを込めて]` `[興奮して]` `[驚いて]` `[感動して]`
`[心配そうに]` `[悲しげに]` `[泣きそうに]` `[泣きながら]` `[すすり泣き]` `[声を震わせて]`
`[怒りを込めて]` `[苛立って]` `[慌てて]` `[焦って]` `[動揺して]` `[自信なさげに]`
`[懇願するように]`

**Pace and pauses:** `[ゆっくりと]` `[ゆっくりと強調して]` `[早口で]` `[急いで]`
`[一気にまくしたてて]` `[一呼吸おいて]` `[少し間を置いて]` `[歌うように]` `[リズミカルに]`

**Volume and force:** `[声を張って]` `[力強く]` `[力を込めて]` `[叫ぶように]` `[叫び]`
`[弱々しく]` `[力なく]`

**Body sounds:** `[ため息]` `[深い溜息]` `[息をのむ]` `[息切れ]` `[荒い息遣い]` `[咳払い]`
`[咳き込みながら]` `[しゃっくり]` `[鼻をすする音]` `[舌打ち]` `[相槌]` `[疑問の声]`

**Space and effects:** `[エコー]` `[リバーブ]` `[電話越しに]` `[スピーカー越しに]` `[遠くから]`
`[口を塞がれて]` `[ナレーション]`

## Example lines

```text
[耳元で][囁き]ねえ…今日もがんばったね。[吐息]えらいえらい。
[くすくす笑い]ふふっ、そんな顔しちゃって。[からかうように]もしかして、照れてるの？
[あくび]ふぁ…[眠そうに]もう眠くなってきちゃった。おやすみ、また明日ね。
[明るく]おかえりなさい！[甘えるように]ずっと待ってたんだよ？
```
