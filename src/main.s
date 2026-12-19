; SENHA for the TK2000 (an original game; the rules are the classic code-breaking game).
;
; The TK2000 hides a code of colored pegs; you have a few tries to find it. After each try the
; clues come: a white marker for each peg of the right color in the right place, a red one for
; each right color in the wrong place. Six levels (tools/mkgfx.py LEVELS): 4 or 5 holes, 6 or 8
; colors, repeats or not, 10 down to 8 tries. Crack a level to go to the next one; a level not
; cracked costs one of three lives and is played again with a new code.
;
; Arrows (or a joystick): left and right pick a hole, up and down change its color (each color
; has its own note), the button (SPACE) or RETURN checks the row. A new row starts as a copy of
; the last one.
;
; Screen (tools/mkgfx.py): the left panel (the name on colored plates, the level, the lives, the
; try, the colors, the clues' key); the board (the secret behind "?" plates at the top, 10 rows,
; row 0 at the bottom, each hole 3 bytes; the clues at bytes 33-36); the message line at the
; bottom, in small capitals drawn pair by pair (PrintStr). Page 2 ($A000) keeps the empty board
; screen, copied to page 1 for each round.

        .setcpu "6502"

KBOUT       = $C000         ; keyboard: row select
KBIN        = $C010         ; keyboard: columns (bit 0: column 0, 1 = down)
CTRL_OFF    = $C05E
SPK         = $C030         ; speaker: toggles on every access
VCOLOR      = $C050
PAGE1       = $C054

KEY_UP      = $01
KEY_DOWN    = $02
KEY_LEFT    = $04
KEY_RIGHT   = $08
KEY_FIRE    = $10           ; SPACE (a joystick's button)
KEY_RET     = $20
KEY_DIRS    = $0F
KEY_ANY     = $3F

LIVES       = 3
RPT_FIRST   = 45            ; the arrows' repeat: first after ~45 x 7 ms, then every ~22
RPT_NEXT    = 22
EMPTY       = $FF           ; a hole with no peg yet

; --- zero page (tools/flowtest.py reads some of it) ---------------------------------------------
keys        = $00           ; held (KEY_x)
oldKeys     = $01
newKeys     = $02           ; pressed since the last look
rnd         = $03           ; 2 bytes
level       = $05           ; 0..NUM_LEVELS-1
lives       = $06
cursor      = $07           ; the hole being changed
rpt         = $08
phase       = $09           ; for the tests: 1 your row, 2 busy, 3 waiting for a key, 4 title
try         = $0A           ; the row being played (0 = the bottom)
holes       = $0B
ncolors     = $0C
tries       = $0D
repeat      = $0E
startLevel  = $0F           ; the level picked on the title
exact       = $10
near        = $11
hv          = $12           ; 0 (4 holes) or 5 (5 holes): HoleCol's part
rowY        = $13           ; the current row's top line
t0          = $14
t1          = $15
t2          = $16
t3          = $17
secret      = $18           ; 5
guess       = $20           ; 5 (EMPTY: no peg)
exactR      = $28           ; 10: each row's clues
nearR       = $32           ; 10
; drawing
ptr         = $40           ; 2 bytes
tl          = $42           ; 2 bytes: a block's data
bcol        = $44
brow        = $45
bw          = $46
bh          = $47
samp        = $48           ; 2 bytes: a flip's row table
sh          = $4A           ; the flip's rows
fh          = $4B           ; the flip's height (0 = whole)
gp          = $4C           ; 2 bytes: the glyph
gx          = $4E
gy          = $4F
strp        = $50           ; 2 bytes
sidx        = $52
gi          = $53
gb          = $54
gk          = $55
px          = $56
pLeft       = $57           ; $80: the pair's left pixel on
pRight      = $58           ; $80: the right one
pWhite      = $59           ; $80: white (the palette bit left alone)
pPal        = $5A           ; $00 or $80
fk          = $5B           ; a flip's kinds
fk2         = $5C
fi          = $5D
curMsg      = $5E           ; the row's message (shown again after a warning)
; sound
bper        = $60
ntog        = $61
nlen        = $62
tptr        = $63           ; 2 bytes
tidx        = $65
tabort      = $66
nmask       = $67
tcnt        = $68
; Unpack
src         = $70           ; 2 bytes
dst         = $72           ; 2 bytes
mptr        = $74           ; 2 bytes
flags       = $76
count       = $77

; --- RAM ---------------------------------------------------------------------------------------
cntS        = $0800         ; 8: each color's pegs in the secret
cntG        = $0808         ; 8: in the guess
TxtBuf      = $0810         ; a string built here (x, color, codes, $FF)

        .segment "CODE"

Start:
        sei
        cld
        ldx     #$FF
        txs
        sta     CTRL_OFF            ; (CTRL not on the columns: it would look like the arrows)
        sta     VCOLOR
        lda     #$5A
        sta     rnd
        lda     #$C3
        sta     rnd+1
        lda     #0
        sta     startLevel

; --- the title: the plates flip to S E N H A; left and right pick the level; the button starts --
Title:
        lda     #<TitleLz
        ldx     #>TitleLz
        ldy     #$A0
        jsr     Unpack
        jsr     CopyPage2
        sta     PAGE1
        jsr     WaitRelease
        lda     #4
        sta     phase
        lda     #30
        jsr     TPause
        jsr     RevealTitle
        jsr     ShowStart
@loop:  lda     #<TuneTitle
        ldx     #>TuneTitle
        jsr     PlayTuneKey
        lda     #60
        jsr     TPause
        ldx     #0                  ; the plates turn back to "?" and show the name again
@hide:  stx     fi
        lda     fi
        ldx     #5
        jsr     FlipTitle
        ldx     fi
        inx
        cpx     #5
        bcc     @hide
        lda     #30
        jsr     TPause
        jsr     RevealTitle
        jmp     @loop
TitleGo:
        lda     #0
        sta     phase
        jsr     WaitRelease

; --- a new game ---------------------------------------------------------------------------------
NewGame:
        lda     startLevel
        sta     level
        lda     #LIVES
        sta     lives
        lda     #<BoardLz           ; page 2: the empty board screen, from now on
        ldx     #>BoardLz
        ldy     #$A0
        jsr     Unpack

; a round: a new code for the level
Round:
        lda     #2
        sta     phase
        jsr     CopyPage2
        ldx     level
        lda     LvHoles,x
        sta     holes
        lda     LvColors,x
        sta     ncolors
        lda     LvTries,x
        sta     tries
        lda     LvRepeat,x
        sta     repeat
        lda     #0
        ldy     holes
        cpy     #5
        bne     :+
        lda     #5
:       sta     hv
        jsr     DrawBoard
        jsr     DrawLives
        jsr     DrawLevelText
        jsr     MakeSecret
        lda     #0
        sta     try
        ldx     #4
        lda     #EMPTY
:       sta     guess,x
        dex
        bpl     :-
        ldx     #9
        lda     #0
:       sta     exactR,x
        sta     nearR,x
        dex
        bpl     :-
        lda     level
        clc
        adc     #MSG_LEVEL1
        jsr     Message
        lda     #<TuneLevel
        ldx     #>TuneLevel
        jsr     PlayTune
        lda     level
        clc
        adc     #MSG_RULE1
        jsr     Message
        lda     #200                ; ~2.6 s to read the rules (a key goes on)
        jsr     PauseKey

; one try: the row starts as a copy of the last one
TryLoop:
        ldx     try
        lda     RowY,x
        sta     rowY
        jsr     DrawTryText
        lda     try
        beq     @fresh
        lda     #0
        sta     t3
@copy:  ldx     t3
        lda     guess,x
        jsr     KindOf
        ldx     t3
        ldy     rowY
        jsr     DrawHole
        inc     t3
        lda     t3
        cmp     holes
        bcc     @copy
@fresh: lda     #0
        sta     cursor
        ldx     try
        inx
        cpx     tries
        bne     @turn
        lda     #MSG_LAST
        sta     curMsg
        jsr     Message
        lda     #<TuneLast
        ldx     #>TuneLast
        jsr     PlayTune
        jmp     @input
@turn:  lda     #MSG_TURN
        sta     curMsg
        jsr     Message
@input: jsr     GuessInput
        lda     #2
        sta     phase
        jsr     Score
        ldx     try
        lda     exact
        sta     exactR,x
        lda     near
        sta     nearR,x
        jsr     ShowClues
        lda     exact
        cmp     holes
        beq     Won
        inc     try
        lda     try
        cmp     tries
        bcs     Lost
        jmp     TryLoop

Won:
        lda     #MSG_WIN
        jsr     Message
        jsr     RevealSecret
        lda     #<TuneWin
        ldx     #>TuneWin
        jsr     PlayTune
        jsr     WaitKey
        inc     level
        lda     level
        cmp     #NUM_LEVELS
        bcs     Champion
        jmp     Round
Champion:
        dec     level               ; (the tests read it: the last level)
        lda     #MSG_CHAMP
        jsr     Message
        jsr     ChampFlash
        lda     #<TuneChamp
        ldx     #>TuneChamp
        jsr     PlayTune
        jsr     WaitKey
        jmp     Title

Lost:
        lda     #MSG_LOSE
        jsr     Message
        jsr     RevealSecret
        lda     #<TuneLose
        ldx     #>TuneLose
        jsr     PlayTune
        jsr     WaitKey
        dec     lives
        jsr     DrawLives
        lda     lives
        bne     @again
        lda     #MSG_OVER
        jsr     Message
        lda     #<TuneOver
        ldx     #>TuneOver
        jsr     PlayTune
        jsr     WaitKey
        jmp     Title
@again: jmp     Round

; --- the board of a round: the secret's plates, the rows (only the level's tries), the legend ----
DrawBoard:
        lda     ncolors             ; 6 colors: the legend without pegs 6 and 7
        cmp     #8
        beq     @plates
        lda     #LEG_B
        sta     bcol
        lda     #LEGEND_Y2
        sta     brow
        lda     #LEG_W
        sta     bw
        lda     #PEG_H
        sta     bh
        jsr     ClearBlock
@plates:
        lda     #0
        sta     t3
@p:     lda     #T_PLATE
        ldx     t3
        ldy     #SECRET_Y
        jsr     DrawHole
        inc     t3
        lda     t3
        cmp     holes
        bcc     @p
        lda     #0
        sta     t2                  ; the row
@r:     ldx     t2
        cpx     tries
        bcs     @done
        lda     RowY,x
        sta     rowY
        lda     #0
        sta     t3
@h:     lda     #T_EMPTY
        ldx     t3
        ldy     rowY
        jsr     DrawHole
        inc     t3
        lda     t3
        cmp     holes
        bcc     @h
        lda     #36                 ; the unscored clues
        jsr     DrawClueIdx
        inc     t2
        bne     @r
@done:  rts

; the tile kind for a guess value (EMPTY: the empty hole)
KindOf:
        cmp     #EMPTY
        bne     :+
        lda     #T_EMPTY
:       rts

; --- the secret ---------------------------------------------------------------------------------
MakeSecret:
        ldx     #0
@k:     stx     t0
@pick:  jsr     Random
        and     #7
        cmp     ncolors
        bcs     @pick
        sta     t1
        ldx     t0
        lda     repeat
        bne     @ok
        ldy     #0                  ; no repeats: not one of the pegs already picked
@chk:   cpy     t0
        bcs     @ok
        lda     secret,y
        cmp     t1
        beq     @pick
        iny
        bne     @chk
@ok:    ldx     t0
        lda     t1
        sta     secret,x
        inx
        cpx     holes
        bcc     @k
        rts

; the clues of guess against secret: exact, near
Score:
        ldx     #7
        lda     #0
:       sta     cntS,x
        sta     cntG,x
        dex
        bpl     :-
        sta     exact
        ldx     #0
@k:     lda     guess,x
        cmp     secret,x
        bne     :+
        inc     exact
:       tay
        lda     cntG,y
        clc
        adc     #1
        sta     cntG,y
        ldy     secret,x
        lda     cntS,y
        clc
        adc     #1
        sta     cntS,y
        inx
        cpx     holes
        bcc     @k
        lda     #0                  ; the colors in common: the sum of the smaller counts
        sta     near
        ldx     #7
@c:     lda     cntS,x
        cmp     cntG,x
        bcc     :+
        lda     cntG,x
:       clc
        adc     near
        sta     near
        dex
        bpl     @c
        lda     near
        sec
        sbc     exact
        sta     near
        rts

; --- your row: the arrows change it, the button checks it ---------------------------------------
GuessInput:
        lda     #1
        sta     phase
        jsr     WaitRelease
        jsr     ArrowOn
        jsr     BracketOn
@loop:  jsr     Random
        jsr     ReadKeys
        lda     newKeys
        and     #KEY_FIRE | KEY_RET
        bne     @check
        lda     newKeys
        and     #KEY_DIRS
        beq     @held
        ldx     #RPT_FIRST
        stx     rpt
        jsr     DoDir
        jmp     @wait
@held:  lda     keys
        and     #KEY_DIRS
        beq     @wait
        dec     rpt
        bne     @wait
        ldx     #RPT_NEXT
        stx     rpt
        jsr     DoDir
@wait:  lda     #5
        jsr     Wait
        jmp     @loop
@check: ldx     #0
@c:     lda     guess,x
        cmp     #EMPTY
        beq     @empty
        inx
        cpx     holes
        bcc     @c
        jsr     BracketOff
        jsr     ArrowOff
        jmp     SubmitSnd
@empty: lda     #MSG_FILL
        jsr     Message
        jsr     Buzz
        lda     #70                 ; ~1 s (a key cuts it short), then the row's message again
        jsr     PauseKey
        lda     curMsg
        jsr     Message
        jmp     @loop

; one arrow (A = the keys): up and down change the color, left and right the hole
DoDir:
        lsr
        bcs     @up
        lsr
        bcs     @down
        lsr
        bcs     @left
        lsr
        bcs     @right
        rts
@left:  lda     cursor
        beq     @edge
        jsr     BracketOff
        dec     cursor
        jmp     @moved
@right: ldx     cursor
        inx
        cpx     holes
        bcs     @edge
        jsr     BracketOff
        inc     cursor
@moved: jsr     BracketOn
        jmp     Tick
@edge:  lda     #90
        ldy     #4
        jmp     Tone
@up:    ldx     cursor
        lda     guess,x
        clc
        adc     #1                  ; (EMPTY + 1 = 0)
        cmp     ncolors
        bcc     @set
        lda     #0
        beq     @set
@down:  ldx     cursor
        lda     guess,x
        cmp     #EMPTY
        beq     @last
        sec
        sbc     #1
        bcs     @set
@last:  ldx     ncolors
        dex
        txa
@set:   ldx     cursor
        sta     guess,x
        ldy     rowY
        jsr     DrawHole
        ldx     cursor
        ldy     guess,x
        lda     PegNote,y
        ldx     #2
        jmp     PlayNote

; the row's marker (left of the board) and the bracket over the hole being changed
ArrowOn:
        lda     #<ArrowT
        sta     tl
        lda     #>ArrowT
        sta     tl+1
        jsr     ArrowAt
        jmp     DrawBlock
ArrowOff:
        jsr     ArrowAt
        jmp     ClearBlock
ArrowAt:
        lda     #ARROW_B
        sta     bcol
        lda     rowY
        clc
        adc     #3
        sta     brow
        lda     #1
        sta     bw
        lda     #6
        sta     bh
        rts

BracketOn:
        lda     #1
        bne     Bracket2
BracketOff:
        lda     #0
Bracket2:
        sta     t2
        lda     rowY
        sec
        sbc     #1
        jsr     @one
        lda     rowY
        clc
        adc     #PEG_H
@one:   sta     brow
        lda     cursor
        clc
        adc     hv
        tax
        lda     HoleCol,x
        sta     bcol
        lda     #3
        sta     bw
        lda     #1
        sta     bh
        lda     t2
        beq     @off
        lda     bcol
        and     #1
        beq     :+
        lda     #3
:       clc
        adc     #<Bracket
        sta     tl
        lda     #>Bracket
        adc     #0
        sta     tl+1
        jmp     DrawBlock
@off:   jmp     ClearBlock

; --- the clues: one marker at a time, each with its sound ------------------------------------------
ShowClues:
        lda     #0
        sta     t0                  ; shown so far
        sta     t1
        lda     exact
        ora     near
        bne     @e
        lda     #0                  ; nothing right: a low thud
        jsr     DrawClueEN
        jmp     Thud
@e:     lda     t0
        cmp     exact
        bcs     @n
        inc     t0
        jsr     DrawClueEN
        lda     #NOTE_EXACT
        ldx     #3
        jsr     PlayNote
        lda     #60
        jsr     Wait
        jmp     @e
@n:     lda     t1
        cmp     near
        bcs     @done
        inc     t1
        jsr     DrawClueEN
        lda     #NOTE_NEAR
        ldx     #3
        jsr     PlayNote
        lda     #60
        jsr     Wait
        jmp     @n
@done:  rts

; the clues t0 exact, t1 near on the current row
DrawClueEN:
        lda     t0
        asl
        sta     t2
        asl
        clc
        adc     t2                  ; t0 x 6
        adc     t1
DrawClueIdx:                        ; (A = e x 6 + n, or 36 the unscored row)
        ldx     hv
        beq     :+
        clc
        adc     #37
:       tax
        lda     ClueTLo,x
        sta     tl
        lda     ClueTHi,x
        sta     tl+1
        lda     #FB_B
        sta     bcol
        lda     rowY
        sta     brow
        lda     #4
        sta     bw
        lda     #12
        sta     bh
        jmp     DrawBlock

; --- the secret shown: each plate flips over to its peg ------------------------------------------
RevealSecret:
        lda     #0
        sta     t3
@k:     lda     #T_PLATE
        sta     fk
        ldx     t3
        lda     secret,x
        sta     fk2
        jsr     FlipHole
        lda     #40
        jsr     Wait
        inc     t3
        lda     t3
        cmp     holes
        bcc     @k
        rts

; hole t3 on row SECRET_Y from kind fk to kind fk2, squashed and grown again
FlipHole:
        lda     #1
        sta     fh
@a:     lda     fk
        jsr     HoleScaled
        jsr     FlipSnd
        inc     fh
        lda     fh
        cmp     #NUM_FLIP
        bcc     @a
        dec     fh
@b:     lda     fk2
        jsr     HoleScaled
        jsr     FlipSnd
        dec     fh
        bpl     @b
        rts

; the hole t3's tile of kind A at row SECRET_Y, height fh
HoleScaled:
        ldx     t3
        jsr     HoleTile
        lda     #SECRET_Y
        sta     brow
        lda     fh                  ; fh x 12
        asl
        asl
        sta     t2
        asl
        clc
        adc     t2
        adc     #<Samp12
        sta     samp
        lda     #>Samp12
        adc     #0
        sta     samp+1
        lda     #12
        sta     sh
        lda     #3
        sta     bw
        jmp     DrawScaled

FlipSnd:
        lda     #$1F
        ldy     #5
        jsr     Noise
        lda     #18
        jmp     Wait

; the champion: the secret's plates and the clues blink a while
ChampFlash:
        lda     #6
        sta     fi
@l:     lda     #0
        sta     t3
@k:     lda     fi
        and     #1
        beq     :+
        lda     #T_PLATE
        bne     @d
:       ldx     t3
        lda     secret,x
@d:     ldx     t3
        ldy     #SECRET_Y
        jsr     DrawHole
        inc     t3
        lda     t3
        cmp     holes
        bcc     @k
        lda     #20
        ldy     #30
        jsr     Tone
        lda     #120
        jsr     Wait
        dec     fi
        bne     @l
        rts

; --- the title ----------------------------------------------------------------------------------
RevealTitle:
        ldx     #0
@l:     stx     fi
        lda     #5
        ldx     fi
        jsr     FlipTitleTo
        lda     #12
        jsr     TPause
        ldx     fi
        inx
        cpx     #5
        bcc     @l
        rts

; plate X: from "?" (5) to its letter
FlipTitleTo:
        stx     fk2
        sta     fk
        jmp     FlipT
; plate A: from its letter to kind X (5 = "?")
FlipTitle:
        stx     fk2
        sta     fi
        sta     fk
FlipT:
        lda     #1
        sta     fh
@a:     lda     fk
        jsr     TitleScaled
        jsr     TFlipSnd
        inc     fh
        lda     fh
        cmp     #NUM_FLIP
        bcc     @a
        dec     fh
@b:     lda     fk2
        jsr     TitleScaled
        jsr     TFlipSnd
        dec     fh
        bpl     @b
        rts

; plate fi's tile A (0-4 a letter, 5 "?") at height fh
TitleScaled:
        tax
        lda     TPlateLo,x
        sta     tl
        lda     TPlateHi,x
        sta     tl+1
        ldx     fi
        lda     TPlateB,x
        sta     bcol
        lda     #TPLATE_Y
        sta     brow
        lda     #4
        sta     bw
        lda     #36
        sta     sh
        ldx     fh
        lda     #<Samp36
        clc
        adc     Mul36,x
        sta     samp
        lda     #>Samp36
        adc     #0
        sta     samp+1
        jmp     DrawScaled
Mul36:      .byte   0, 36, 72, 108

TFlipSnd:
        lda     #$3F
        ldy     #8
        jsr     Noise
        lda     #2
        jmp     TPause

; the level's lines on the title
ShowStart:
        lda     startLevel
        clc
        adc     #MSG_TLEVEL1
        ldx     #TLEVEL_Y
        jsr     MessageAt
        lda     startLevel
        clc
        adc     #MSG_RULE1
        ldx     #TRULE_Y
        jmp     MessageAt

; the title's keys: left and right the level, down or the button go
TitleKey:
        jsr     Random
        jsr     ReadKeys
        lda     newKeys
        and     #KEY_DOWN | KEY_FIRE | KEY_RET
        bne     @go
        lda     newKeys
        and     #KEY_LEFT
        bne     @less
        lda     newKeys
        and     #KEY_RIGHT
        bne     @more
@no:    rts
@less:  lda     startLevel
        beq     @no
        dec     startLevel
        jmp     @show
@more:  lda     startLevel
        cmp     #NUM_LEVELS - 1
        bcs     @no
        inc     startLevel
@show:  jsr     Tick
        jmp     ShowStart
@go:    ldx     #$FF
        txs
        jmp     TitleGo

; A x ~13 ms, watching the keys
TPause:
        sta     tcnt
@l:     jsr     TitleKey
        lda     #10
        jsr     Wait
        dec     tcnt
        bne     @l
        rts

; --- the panel ----------------------------------------------------------------------------------
DrawLives:
        ldx     lives
        lda     LivesOff,x
        clc
        adc     #<LivesT
        sta     tl
        lda     #>LivesT
        adc     #0
        sta     tl+1
        lda     #LIFE_B
        sta     bcol
        lda     #LIFE_Y
        sta     brow
        lda     #LIFE_W
        sta     bw
        lda     #LIFE_H
        sta     bh
        jmp     DrawBlock
LivesOff:   .byte   0, LIFE_W * LIFE_H, 2 * LIFE_W * LIFE_H, 3 * LIFE_W * LIFE_H

; "NÍVEL n" (green)
DrawLevelText:
        lda     #0
        sta     bcol
        lda     #LEVEL_Y - 3
        sta     brow
        lda     #LIFE_B
        sta     bw
        lda     #15
        sta     bh
        jsr     ClearBlock
        ldx     #0
        lda     #2
        jsr     Put
        lda     #1                  ; green
        jsr     Put
        lda     #CH_N
        jsr     Put
        lda     #CH_II
        jsr     Put
        lda     #CH_V
        jsr     Put
        lda     #CH_E
        jsr     Put
        lda     #CH_L
        jsr     Put
        lda     #CH_SP
        jsr     Put
        lda     level
        clc
        adc     #CH_0 + 1
        jsr     Put
        lda     #LEVEL_Y
        jmp     PrintBuf

; "VEZ n DE m" (green)
DrawTryText:
        lda     #0
        sta     bcol
        lda     #TRY_Y - 3
        sta     brow
        lda     #16
        sta     bw
        lda     #15
        sta     bh
        jsr     ClearBlock
        ldx     #0
        lda     #2
        jsr     Put
        lda     #1
        jsr     Put
        lda     #CH_V
        jsr     Put
        lda     #CH_E
        jsr     Put
        lda     #CH_Z
        jsr     Put
        lda     #CH_SP
        jsr     Put
        lda     try
        clc
        adc     #1
        jsr     PutNum
        lda     #CH_SP
        jsr     Put
        lda     #CH_D
        jsr     Put
        lda     #CH_E
        jsr     Put
        lda     #CH_SP
        jsr     Put
        lda     tries
        jsr     PutNum
        lda     #TRY_Y
        jmp     PrintBuf

; A (1-19) as decimal into TxtBuf at X
PutNum:
        cmp     #10
        bcc     @one
        sbc     #10
        pha
        lda     #CH_0 + 1
        jsr     Put
        pla
@one:   clc
        adc     #CH_0
Put:
        sta     TxtBuf,x
        inx
        rts

; TxtBuf (X = its length) printed at row A
PrintBuf:
        sta     gy
        lda     #$FF
        sta     TxtBuf,x
        lda     #<TxtBuf
        sta     strp
        lda     #>TxtBuf
        sta     strp+1
        jmp     PrintStr

; --- text: small capitals, dot by dot ------------------------------------------------------------
; the message A on the bottom line (cleared first)
Message:
        ldx     #MSG_Y
MessageAt:                          ; (X = the row)
        stx     gy
        tay
        lda     MsgLo,y
        sta     strp
        lda     MsgHi,y
        sta     strp+1
        lda     #0
        sta     bcol
        lda     gy
        sec
        sbc     #3
        sta     brow
        lda     #40
        sta     bw
        lda     #15
        sta     bh
        jsr     ClearBlock
        ; fall through
; the string at strp (x pair, color code, characters, $FF) at row gy
PrintStr:
        ldy     #0
        lda     (strp),y
        sta     gx
        iny
        lda     (strp),y
        tax
        lda     ColL,x
        sta     pLeft
        lda     ColR,x
        sta     pRight
        lda     ColW,x
        sta     pWhite
        lda     ColP,x
        sta     pPal
        iny
@c:     lda     (strp),y
        cmp     #$FF
        beq     @done
        sty     sidx
        jsr     DrawGlyph
        lda     gx
        clc
        adc     #4
        sta     gx
        ldy     sidx
        iny
        bne     @c
@done:  rts

ColL:       .byte   $80, $80, $00, $80, $00     ; white, green, blue, cyan, red
ColR:       .byte   $80, $00, $80, $00, $80
ColW:       .byte   $80, $00, $00, $00, $00
ColP:       .byte   $00, $00, $00, $80, $80

; the character A at pair gx, row gy (accents from gy - 3, the cedilla at gy + 10)
DrawGlyph:
        sta     gp
        lda     #0
        sta     gp+1
        asl     gp
        rol     gp+1
        asl     gp
        rol     gp+1
        asl     gp
        rol     gp+1
        lda     gp
        clc
        adc     #<CapsFont
        sta     gp
        lda     gp+1
        adc     #>CapsFont
        sta     gp+1
        ldy     #0
@row:   sty     gi
        lda     (gp),y
        beq     @next
        sta     gb
        lda     #0
        sta     gk
@k:     asl     gb                  ; bit 2 = the left dot: shifted up to bit 7
        lda     gb
        and     #$08
        beq     @nk
        ldx     gi
        lda     gy
        clc
        adc     GDy,x
        tay
        lda     gx
        clc
        adc     gk
        tax
        jsr     PlotPair
        ldx     gi
        lda     GRep,x
        beq     @nk
        iny
        ldx     px
        jsr     PlotPair
@nk:    inc     gk
        lda     gk
        cmp     #3
        bcc     @k
@next:  ldy     gi
        iny
        cpy     #8
        bcc     @row
        rts

; (gb is shifted left before the test: bit 2 reaches bit 3 first, then bit 1, then bit 0)
GDy:        .byte   <-3, <-2, 0, 2, 4, 6, 8, 10
GRep:       .byte   0, 0, 1, 1, 1, 1, 1, 1

; one pair at pair X, row Y in the color of pLeft/pRight/pWhite/pPal
PlotPair:
        stx     px
        sty     t0
        lda     LineLo,y
        sta     ptr
        lda     LineHi,y
        sta     ptr+1
        ldy     PairBL,x
        lda     (ptr),y
        bit     pWhite
        bmi     :+
        and     #$7F
        ora     pPal
:       bit     pLeft
        bpl     :+
        ora     PairML,x
:       sta     (ptr),y
        bit     pRight
        bpl     @done
        ldy     PairBR,x
        lda     (ptr),y
        bit     pWhite
        bmi     :+
        and     #$7F
        ora     pPal
:       ora     PairMR,x
        sta     (ptr),y
@done:  ldx     px
        ldy     t0
        rts

; --- blocks ---------------------------------------------------------------------------------------
; the hole X's tile of kind A on row Y
DrawHole:
        sty     brow
        jsr     HoleTile
        lda     #3
        sta     bw
        lda     #12
        sta     bh
        jmp     DrawBlock

; tl = the tile of kind A for hole X (bcol set)
HoleTile:
        sta     t1
        txa
        clc
        adc     hv
        tax
        lda     HoleCol,x
        sta     bcol
        and     #1
        beq     :+
        lda     #11
:       clc
        adc     t1
        tax
        lda     HoleTLo,x
        sta     tl
        lda     HoleTHi,x
        sta     tl+1
        rts

; a bw x bh block at tl to bcol, brow (tl moves past it)
DrawBlock:
@row:   ldx     brow
        lda     LineLo,x
        clc
        adc     bcol
        sta     ptr
        lda     LineHi,x
        sta     ptr+1
        ldy     #0
@b:     lda     (tl),y
        sta     (ptr),y
        iny
        cpy     bw
        bcc     @b
        lda     tl
        clc
        adc     bw
        sta     tl
        bcc     :+
        inc     tl+1
:       inc     brow
        dec     bh
        bne     @row
        rts

; a bw x bh block of black at bcol, brow
ClearBlock:
@row:   ldx     brow
        lda     LineLo,x
        clc
        adc     bcol
        sta     ptr
        lda     LineHi,x
        sta     ptr+1
        lda     #0
        ldy     bw
        dey
:       sta     (ptr),y
        dey
        bpl     :-
        inc     brow
        dec     bh
        bne     @row
        rts

; the tile tl (bw bytes x sh rows) squashed: row j shows the tile's row samp[j] ($FF: black)
DrawScaled:
        lda     #0
        sta     gi
@row:   ldx     brow
        lda     LineLo,x
        clc
        adc     bcol
        sta     ptr
        lda     LineHi,x
        sta     ptr+1
        ldy     gi
        lda     (samp),y
        cmp     #$FF
        beq     @black
        tax                         ; gp = tl + row x bw
        lda     tl
        sta     gp
        lda     tl+1
        sta     gp+1
        cpx     #0
        beq     @copy
@m:     lda     gp
        clc
        adc     bw
        sta     gp
        bcc     :+
        inc     gp+1
:       dex
        bne     @m
@copy:  ldy     bw
        dey
:       lda     (gp),y
        sta     (ptr),y
        dey
        bpl     :-
        bmi     @next
@black: ldy     bw
        dey
        lda     #0
:       sta     (ptr),y
        dey
        bpl     :-
@next:  inc     brow
        inc     gi
        lda     gi
        cmp     sh
        bcc     @row
        rts

; page 2 to page 1
CopyPage2:
        lda     #$A0
        sta     src+1
        lda     #$20
        sta     dst+1
        ldy     #0
        sty     src
        sty     dst
        ldx     #32
:       lda     (src),y
        sta     (dst),y
        iny
        bne     :-
        inc     src+1
        inc     dst+1
        dex
        bne     :-
        rts

; --- sound -----------------------------------------------------------------------------------------
; Y half periods of A (each 9 x A + 11 cycles)
Tone:
        sta     bper
@t:     lda     SPK
        ldx     bper
@d:     dex
        nop
        nop
        bne     @d
        dey
        bne     @t
        rts

Tick:
        lda     #24
        ldy     #6
        jmp     Tone

Buzz:
        lda     #200
        ldy     #30
        jsr     Tone
        lda     #230
        ldy     #30
        jmp     Tone

; the row checked: a quick rising chirp
SubmitSnd:
        lda     #80
        sta     t2
@l:     lda     t2
        ldy     #3
        jsr     Tone
        lda     t2
        sec
        sbc     #6
        sta     t2
        cmp     #20
        bcs     @l
        lda     #80
        jmp     Wait

; nothing right: a low thud
Thud:
        lda     #$7F
        ldy     #20
        jsr     Noise
        lda     #250
        ldy     #8
        jmp     Tone

; Y clicks at random intervals (A: the mask of the delay)
Noise:
        sta     nmask
@l:     jsr     Random
        and     nmask
        tax
        inx
@d:     dex
        bne     @d
        lda     SPK
        dey
        bne     @l
        rts

; A = a note (tools/mksnd.py; 0 a rest), X = units of 1/30 s
PlayNote:
        stx     nlen
        tay
        beq     @rest
        lda     NoteP,y
        sta     bper
        lda     NoteT,y
        sta     ntog
@u:     ldy     ntog
@t:     lda     SPK
        ldx     bper
@d:     dex
        nop
        nop
        bne     @d
        dey
        bne     @t
        dec     nlen
        bne     @u
        rts
@rest:  ldy     #27                 ; ~1/30 s
@r1:    ldx     #0
@r2:    dex
        bne     @r2
        dey
        bne     @r1
        dec     nlen
        bne     @rest
        rts

; the tune at A/X: pairs (note, units), (0, 0) ends. PlayTuneKey (the title's): TitleKey
; between the notes
PlayTune:
        ldy     #0
        beq     :+
PlayTuneKey:
        ldy     #1
:       sty     tabort
        sta     tptr
        stx     tptr+1
        ldy     #0
@n:     sty     tidx
        lda     tabort
        beq     :+
        jsr     TitleKey
        ldy     tidx
:       lda     (tptr),y
        sta     t0
        iny
        lda     (tptr),y
        beq     @end
        tax
        iny
        sty     tidx
        lda     t0
        jsr     PlayNote
        ldy     tidx
        jmp     @n
@end:   clc
        rts

; --- keys, time, random numbers, unpacking -------------------------------------------------------
ReadKeys:
        lda     keys
        sta     oldKeys
        lda     #0
        sta     keys
        ldx     #5
@k:     lda     KeyRow,x
        sta     KBOUT
        lda     KBIN
        lsr
        bcc     :+
        lda     KeyBit,x
        ora     keys
        sta     keys
:       dex
        bpl     @k
        lda     oldKeys
        eor     #$FF
        and     keys
        sta     newKeys
        lda     keys
        rts

KeyRow:     .byte   $40, $20, $08, $10, $04, $80    ; UP, DOWN, LEFT, RIGHT, SPACE, RETURN
KeyBit:     .byte   $01, $02, $04, $08, $10, $20

WaitKey:
        lda     #3
        sta     phase
        jsr     WaitRelease
@l:     jsr     Random
        jsr     ReadKeys
        and     #KEY_ANY
        beq     @l
        lda     #2
        sta     phase
        jsr     Tick
        jmp     WaitRelease

; A x ~13 ms, or until a key is pressed
PauseKey:
        sta     tcnt
        jsr     WaitRelease
@l:     jsr     Random
        jsr     ReadKeys
        lda     newKeys
        and     #KEY_ANY
        bne     @done
        lda     #10
        jsr     Wait
        dec     tcnt
        bne     @l
@done:  rts

WaitRelease:
@l:     jsr     Random
        jsr     ReadKeys
        and     #KEY_ANY
        bne     @l
        lda     #20                 ; (the key's bounce)
        jmp     Wait

; A x ~1.3 ms
Wait:
        tay
@o:     ldx     #0
@i:     dex
        bne     @i
        dey
        bne     @o
        rts

Random:                             ; 16-bit Galois LFSR; A = the low byte
        lsr     rnd+1
        ror     rnd
        bcc     :+
        lda     rnd+1
        eor     #$B4
        sta     rnd+1
:       lda     rnd
        rts

; unpack (tools/lz.py format) from A/X (low, high) to the page at Y * 256
Unpack:
        sta     src
        stx     src+1
        sty     dst+1
        lda     #0
        sta     dst
        ldy     #0
@group: lda     (src),y
        sta     flags
        jsr     @next
        lda     #8
        sta     count
@item:  lsr     flags
        bcs     @match
        lda     (src),y
        sta     (dst),y
        jsr     @next
        jsr     @out
        jmp     @done
@match: lda     (src),y             ; distance (low), then distance high << 4 | length - 3
        sta     mptr
        jsr     @next
        lda     (src),y
        jsr     @next
        pha
        lsr
        lsr
        lsr
        lsr
        sta     mptr+1
        ora     mptr
        bne     :+
        pla                         ; distance 0: the end
        rts
:       sec
        lda     dst
        sbc     mptr
        sta     mptr
        lda     dst+1
        sbc     mptr+1
        sta     mptr+1
        pla
        and     #$0F
        clc
        adc     #3
        tax
@copy:  lda     (mptr),y
        sta     (dst),y
        inc     mptr
        bne     :+
        inc     mptr+1
:       jsr     @out
        dex
        bne     @copy
@done:  dec     count
        bne     @item
        beq     @group
@next:  inc     src
        bne     :+
        inc     src+1
:       rts
@out:   inc     dst
        bne     :+
        inc     dst+1
:       rts

        .segment "RODATA"

        .include "gfx.inc"
        .include "snd.inc"
TitleLz:    .incbin "build/title.lz"
BoardLz:    .incbin "build/board.lz"
