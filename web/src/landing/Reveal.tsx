import { motion } from "framer-motion";
import type { ReactNode } from "react";

/** Fade/slide in once when scrolled into view (disabled by MotionConfig reducedMotion="user"). */
export function Reveal({ children, delay = 0, className }: { children: ReactNode; delay?: number; className?: string }) {
  return (
    <motion.div
      className={className}
      initial={{ opacity: 0, y: 16 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: "-60px" }}
      transition={{ duration: 0.25, delay, ease: [0.22, 1, 0.36, 1] }}
    >
      {children}
    </motion.div>
  );
}

export function SectionHeading({ eyebrow, title, children }: { eyebrow: string; title: ReactNode; children?: ReactNode }) {
  return (
    <Reveal className="mx-auto mb-12 max-w-2xl text-center">
      <p className="mb-3 font-mono text-xs tracking-[0.2em] text-accent-soft uppercase">{eyebrow}</p>
      <h2 className="text-3xl font-semibold tracking-tight text-fg-strong sm:text-4xl">{title}</h2>
      {children && <p className="mt-4 text-[15px] leading-relaxed text-muted">{children}</p>}
    </Reveal>
  );
}
