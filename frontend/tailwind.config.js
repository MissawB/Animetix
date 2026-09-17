/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  // Classes fournies par l'API (donc absentes des sources -> sinon purgées).
  // Dégradés des cards « Défi quotidien » (backend api/labs/dashboards.py) :
  // sans ce safelist, les cards perdent leur fond dégradé et s'affichent vides.
  safelist: [
    'from-blue-600',
    'to-indigo-900',
    'from-rose-500',
    'to-red-900',
    'from-purple-600',
    'to-fuchsia-900',
  ],
  darkMode: ['class', '[data-bs-theme="dark"]'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'ui-sans-serif', 'system-ui'],
        manga: ['Montserrat', 'sans-serif'],
        brush: ['"Permanent Marker"', 'cursive'],
      },
      colors: {
        'brand-primary': 'rgb(var(--color-primary) / <alpha-value>)',
        'brand-secondary': 'rgb(var(--color-secondary) / <alpha-value>)',
        'brand-success': 'rgb(var(--color-success) / <alpha-value>)',
        'brand-danger': 'rgb(var(--color-danger) / <alpha-value>)',
        'brand-warning': 'rgb(var(--color-warning) / <alpha-value>)',
        'brand-accent': 'rgb(var(--color-accent) / <alpha-value>)',
        'brand-drift': 'var(--color-accent-drift)',
        'surface-bg': 'rgb(var(--color-bg) / <alpha-value>)',
        'surface-text': 'rgb(var(--color-text) / <alpha-value>)',
        'surface-card': 'rgb(var(--color-card) / <alpha-value>)',
        // Un token par rôle SÉMANTIQUE, chacun avec sa valeur dans les deux
        // éditions (cf. index.css). Sans eux la conversion d'une page est
        // impossible : aucune couleur de l'édition de nuit ne tient sur du
        // papier — le crème tombe à 1.13:1, le jaune à 1.73, le shu à 3.97.
        'surface-muted': 'rgb(var(--color-muted) / <alpha-value>)',
        'accent-ink': 'rgb(var(--color-accent-ink) / <alpha-value>)',
        'info-ink': 'rgb(var(--color-info-ink) / <alpha-value>)',
        'warning-ink': 'rgb(var(--color-warning-ink) / <alpha-value>)',
        'on-accent': 'rgb(var(--color-on-accent) / <alpha-value>)',

        // Accent SHU (édition de nuit). Un seul rouge ne peut pas atteindre 4.5:1
        // à la fois en TEXTE sur fond sombre (doit être clair) et en FOND sous
        // texte crème (doit être foncé). D'où deux tokens accessibles :
        //  - `shu`        : le rouge de marque pour les FONDS, à associer à un
        //                   texte ink (#0B0C10) -> 4.86:1.
        //  - `shu-bright` : rouge plus clair pour le TEXTE sur fond sombre
        //                   (logo, accents) -> ~5.5:1 sur l'ink.
        shu: '#E8442B',
        'shu-bright': '#FF6A4D',

        // `kon` (紺, le bleu-marine traditionnel) est au bleu ce que `shu` est
        // au rouge : une encre INVARIANTE, utilisée en fond. Même règle et même
        // raison — un seul bleu ne peut pas servir de fond et de texte : en
        // surface il porte une encre sombre (4.74 en matin, 5.07 en nuit), mais
        // en TEXTE il tombe à 3.11 sur du papier. D'où `info-ink` en regard.
        kon: '#5D7FD3',

        // `kin` (金, l'or) : la troisième encre de sceau du kit (shu, kin, ai).
        // INVARIANTE elle aussi, réservée aux SURFACES (fonds, teintes, lueurs)
        // sous une encre `on-accent` ; en texte, c'est `warning-ink` qui suit
        // le thème (l'or tombe à 1.73:1 sur le papier). `kin-dark` est son
        // survol. Nommer ces deux valeurs a remplacé 181 classes `-[#hex]`
        // (2026-09-17) sans changer un pixel.
        kin: '#FDB913',
        'kin-dark': '#E0A50F',

        // Marques tierces des boutons de connexion : leurs couleurs officielles,
        // invariantes par définition.
        discord: '#5865F2',
        mal: '#2E51A2',

        // Cyberpunk
        'cyberpunk-bg': '#050505',
        'cyberpunk-panel': 'rgba(255, 255, 255, 0.05)',
        'cyberpunk-panelBorder': 'rgba(255, 255, 255, 0.1)',
        'cyberpunk-neonCyan': '#00F3FF',
        'cyberpunk-neonMagenta': '#FF00FF',

        // Legacy compat (if needed)
        'anime-accent': 'rgb(var(--color-accent) / <alpha-value>)',
        'anime-accent-dark': '#e0a50f',
        'anime-success': 'rgb(var(--color-success) / <alpha-value>)',
        'anime-error': 'rgb(var(--color-danger) / <alpha-value>)',
        'anime-dark-bg': '#0a0a0f',
        'anime-dark-card': '#15151f',
        'anime-light-text': '#0f0f1a',
        'anime-dark-text': '#f4f1e8',

        // Navy Palette (Design System Core)
        navy: {
          50: '#f0f4f8',
          100: '#d9e2ec',
          200: '#bcccdc',
          300: '#9fb3c8',
          400: '#829ab1',
          500: '#627d98',
          600: '#486581',
          700: '#334e68',
          800: '#243b53',
          900: '#1a1a2e',
          950: '#0f0f1a',
        },
        cream: {
          50: '#fffcf0',
          DEFAULT: '#fffcf0',
        },
      },
      borderRadius: {
        'token-card': 'var(--radius-card)',
        'token-button': 'var(--radius-button)',
      },
      borderWidth: {
        'token-card': 'var(--border-width-card)',
      },
      boxShadow: {
        'token-card': 'var(--shadow-card)',
      },
      animation: {
        'fade-in': 'fadeIn 0.4s ease-out',
        'slide-up': 'slideUp 0.4s ease-out',
        'pulse-glow': 'pulseGlow 2s ease-in-out infinite',
        float: 'float 6s ease-in-out infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0', transform: 'scale(0.95)' },
          '100%': { opacity: '1', transform: 'scale(1)' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(20px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        pulseGlow: {
          '0%, 100%': { boxShadow: '0 0 15px rgba(253, 185, 19, 0.5)' },
          '50%': { boxShadow: '0 0 30px rgba(217, 119, 6, 0.8)' },
        },
        float: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-10px)' },
        },
      },
    },
  },
  plugins: [],
};
