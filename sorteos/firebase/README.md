# Firebase de Sorteoteca (cuentas, votos, comentarios y propuestas)

**Estado (4-12-2026): configurado.** Proyecto `sorteoteca` (el mismo de la app Android), Firestore `(default)` en
`eur3`, Authentication con Google y correo/contraseña, dominio `shantiappslab.github.io` autorizado, app web
«Web de sorteos» registrada y su clave limitada a `https://shantiappslab.github.io/*` y `https://sorteoteca.firebaseapp.com/*`.
Las reglas publicadas son las de `firestore.rules`: si se cambian, hay que volver a publicarlas en la consola.

Igual que en PiriSnow: cuentas con **Firebase Authentication** (Google o correo verificado) y votos en
**Firestore**, en el **plan Spark** (gratis, sin tarjeta: si se pasan los límites diarios deja de funcionar
hasta el día siguiente, pero no cobra nunca). Mientras `sorteos/web.json` no tenga proyecto y clave, la web
funciona igual pero sin votos ni cuentas.

Proyecto propio, separado del de PiriSnow (`vessant-236a8`): así las cuentas y los límites de uno no afectan al otro,
y al entrar con Google sale el nombre de esta web y no el de PiriSnow.

## Pasos (unos 10 minutos)

1. <https://console.firebase.google.com> → **Añadir proyecto** → el nombre de la web (cuando lo elijamos).
   Google Analytics: no hace falta. Comprueba que el plan es **Spark**.
2. **Firestore Database** → *Crear base de datos* → modo de producción → ubicación `eur3 (europe-west)`
   (no se puede cambiar después).
3. **Firestore → Reglas**: pega el contenido de `firestore.rules` y publícalas.
4. **Authentication** → *Comenzar* → *Método de inicio de sesión*: activa **Google** (pon como nombre público
   el de la web y tu correo de asistencia) y **Correo electrónico/contraseña**.
5. **Authentication → Configuración → Dominios autorizados**: añade `shantiappslab.github.io`.
6. **Configuración del proyecto → General → Tus apps → Web (</>)**: registra la app «Web de sorteos» (sin Hosting).
   Copia el `projectId` y la `apiKey`.
7. Restringe esa clave en <https://console.cloud.google.com/apis/credentials> (mismo proyecto):
   - *Restricciones de aplicación*: **Sitios web** → `https://shantiappslab.github.io/*` y, para el dominio de las
     ventanas de inicio de sesión, `https://<projectId>.firebaseapp.com/*`.
   - *Restricciones de API*: Cloud Firestore API, Identity Toolkit API y Token Service API.
8. Pon el `projectId` y la `apiKey` en `sorteos/web.json` (`firebase.proyecto` y `firebase.clave`) y ejecuta
   `python3 sorteos/bot/genera_web.py`, o deja que lo haga el workflow al subirlo.

## Datos que se guardan

- `sorteos/{id}`: `grados` (la suma de votos). Lectura pública.
- `sorteos/{id}/votos/{uid}`: `valor` (+1 o −1) y `creado`. Solo lo lee su dueño.
- `comentarios/{id}`: `sorteo`, `uid`, `nombre`, `texto` (sin enlaces), `creado`. Lectura pública; lo borra su autor.
- `denuncias/{comentario}_{uid}`: una por cuenta y comentario. Lectura pública (la lee el bot).
- `propuestas/{id}`: `url`, `nota`, `uid`, `creado`. Lectura pública (la lee el bot).
- `limites/{uid}`: hora del último comentario y de la última propuesta (uno cada 30 s, una por minuto).

El bot `sorteos/bot/comunidad.py` (GitHub Actions, cada 2 horas, sin credenciales) lee lo público y publica
`sorteos/datos/comunidad.json` (comentarios ocultos y contadores) y `sorteos/propuestas.json` (para la tarea de IA).

Las reglas exigen que el voto y el contador cambien en la misma operación y cuadren: no se puede votar dos veces
ni inflar el contador a mano.

## Límites del plan Spark

50.000 lecturas y 20.000 escrituras al día. Cada visita a una página lee un documento por sorteo con votos
(unos 10-50), y cada voto son 2 escrituras: da para unos mil visitantes al día. Si se queda corto, el siguiente paso
es que un GitHub Action lea los votos una vez cada hora y los escriba en `sorteos.json` (una sola lectura por sorteo).
