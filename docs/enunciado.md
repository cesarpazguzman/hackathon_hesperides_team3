# Enunciado

Copiado tal cual el martes 8 a las 13:00, sin resumir. Solo se han arreglado los espacios que se pierden al copiar del
PDF. El agente lo lee desde aquí (lo dice AGENTS.md).

---

**El enunciado del hackathon**

Talleres de programación agéntica e IA. Defensas el miércoles 9 de diciembre de 2026.

Tenéis hasta el miércoles 9 a las 19:00 hora peninsular (18:00 en Canarias). No lo dice todo, a propósito: decidir
qué construís es parte del trabajo.

**El problema**

Construid algo útil para una decisión financiera en lo que al menos dos piezas se hablen por un protocolo de agentes:
un agente con una herramienta vuestra, o un agente con otro agente. Tiene que pasar dentro del producto, cuando
alguien lo usa, y no solo mientras lo programáis.

Elegid un punto de partida:

1. **De agente a herramienta.** Algo vuestro, un cálculo, unos datos o lo que defendisteis en el simulacro, que
   cualquier agente pueda usar sin vosotros delante.
2. **De agente a agente.** Dos agentes con papeles distintos que se pasan trabajo: uno propone y otro revisa, uno
   busca y otro decide. Que se vea qué se dicen.
3. **Varios a la vez.** Agentes que leen y escriben lo mismo: una cartera, un libro de órdenes, un cuaderno de
   resultados. ¿Qué pasa cuando dos escriben a la vez?
4. **El vuestro.** Un problema que os importe y en el que el protocolo haga falta. Decid en una línea por qué hace
   falta.

Decid para quién es y qué decisión toma con ello. Las cifras, con su fuente. El protocolo puede ser uno que ya existe
o uno vuestro, si sabéis defender por qué.

**El extra: que sea rápido**

Para quien quiera ir más lejos. Medid cuánto tarda un mensaje en ir de una pieza a otra y cuántos caben por segundo,
separando lo que tarda el modelo de lo que tarda el mensaje. Cambiad algo y medid otra vez. Qué es «rápido» en
vuestro caso lo decidís y lo defendéis vosotros. No resta a nadie: separa el 8 del 10.

**Trabajad juntos, y que se vea**

Miramos el historial del repositorio. Tiene que verse el día entero y a todo el equipo: commits de todos, con mensajes
que digan qué cambia, y mejor con issues y pull requests. Lo que hacen vuestros agentes también deja rastro. No vale
que una persona lo haga sola y las demás se lo estudien.

**Lo que ya os pedí**

Sigue igual y está en el foro «Después de la clase 9»: el repositorio, un enlace que funcione, cada persona con su
parte, el diagrama de cómo fluyen los datos, por qué ese stack, algo de lo visto en clase dentro del producto y la
tabla de antes y después. Menos es más.

La entrega es una por equipo, en Canvas. Las defensas empiezan a las 20:00 (19:00 en Canarias): hasta 8 minutos por
equipo y 5 de preguntas.

**Cómo se puntúa**

Vuestra nota es un 70 % la del equipo y un 30 % cómo defendéis vuestra parte. Quien no sabe explicar lo suyo no pasa
de un 6 aunque el producto funcione.

En la del equipo, sobre 100: problema y utilidad, 20; agentes dentro del producto, 20; rigor financiero, 15;
medición, 15; defensa, 15; decisiones de ingeniería, 8; colaboración en el repositorio, 7.

---

## Requisitos explícitos

- [ ] Útil para una **decisión financiera**: para quién es y qué decide con ello.
- [ ] **Al menos dos piezas hablan por un protocolo de agentes** (agente ↔ herramienta o agente ↔ agente), **dentro
      del producto, cuando alguien lo usa**.
- [ ] Si es agente ↔ agente: papeles distintos y **que se vea qué se dicen**.
- [ ] Las cifras, **con su fuente**.
- [ ] Protocolo existente o propio, **defendido**.
- [ ] Historial con **commits de los tres durante todo el día**, mensajes claros, issues y PR. **Rastro de los agentes.**
- [ ] Repo, enlace que funciona, cada persona con su parte, diagrama de flujo de datos, por qué el stack, algo de
      clase dentro, tabla de antes y después. Menos es más.
- [ ] Entrega en Canvas antes del miércoles 9 a las 19:00. Defensa: 8 min + 5 de preguntas.
- [ ] Extra: latencia por mensaje y mensajes por segundo, **modelo separado del mensaje**, cambiar algo y volver a medir.

## Lo que el enunciado NO dice (lo decidimos nosotros → docs/decisiones.md)

- Qué decisión financiera y para quién.
- Qué protocolo (MCP, A2A o uno propio) y qué papeles tienen los agentes.
- Qué es «rápido» en nuestro caso.
- Qué cambiamos entre el antes y el después.
