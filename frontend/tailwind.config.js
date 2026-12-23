/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ivory: '#F7F9F4',
        sage: {
          50: '#F7F9F4',
          100: '#E9F2E3',
          200: '#DCEFD0',
          300: '#C2E2B0',
          400: '#9DCF81',
          500: '#75B64A',
          600: '#5E9A38',
          700: '#497A2F',
          800: '#355C36',
          900: '#264227',
        },
        leaf: '#75B64A',
        forest: '#355C36',
        ink: '#30362F',
        muted: '#858B80',
        warm: '#F4D58B',
        line: '#E9EDE5',
      },
      fontFamily: {
        sans: ['"DM Sans"', 'Manrope', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
        display: ['Manrope', '"DM Sans"', 'Inter', 'ui-sans-serif', 'system-ui', 'sans-serif'],
      },
      boxShadow: {
        soft: '0 8px 30px -12px rgba(48, 54, 47, 0.08)',
        card: '0 4px 20px -8px rgba(53, 92, 54, 0.07)',
        lift: '0 16px 40px -14px rgba(53, 92, 54, 0.14)',
        pill: '0 6px 18px -6px rgba(117, 182, 74, 0.35)',
      },
      borderRadius: {
        '4xl': '2rem',
      },
    },
  },
  plugins: [],
};
