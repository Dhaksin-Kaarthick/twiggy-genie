import { useEffect, useState } from 'react';

interface Props {
  src: string;
  fallbackSrc?: string;
  alt: string;
  className?: string;
  eager?: boolean;
}

/**
 * Reliable dish/restaurant photo with graceful multi-step error fallback.
 * Never displays a broken image icon even if an asset fails to load.
 */
export default function DishImage({
  src,
  fallbackSrc = '/images/hero-bowl.jpg',
  alt,
  className = '',
  eager = false,
}: Props) {
  const [currentSrc, setCurrentSrc] = useState(src);
  const [step, setStep] = useState(0);

  useEffect(() => {
    setCurrentSrc(src);
    setStep(0);
  }, [src]);

  const handleError = () => {
    if (step === 0 && fallbackSrc && currentSrc !== fallbackSrc) {
      setStep(1);
      setCurrentSrc(fallbackSrc);
    } else if (step < 2 && currentSrc !== '/images/hero-bowl.jpg') {
      setStep(2);
      setCurrentSrc('/images/hero-bowl.jpg');
    }
  };

  return (
    <img
      src={currentSrc}
      alt={alt}
      loading={eager ? 'eager' : 'lazy'}
      decoding="async"
      onError={handleError}
      className={className}
    />
  );
}
