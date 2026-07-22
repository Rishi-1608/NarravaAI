import { AnimatePresence, motion } from "framer-motion";

const variants = {
  initial: { opacity: 0, y: 18, filter: "blur(6px)" },
  animate: { opacity: 1, y: 0, filter: "blur(0px)" },
  exit: { opacity: 0, y: -14, filter: "blur(6px)" },
};

export default function PageTransition({ viewKey, children }) {
  return (
    <AnimatePresence mode="wait">
      <motion.div
        key={viewKey}
        variants={variants}
        initial="initial"
        animate="animate"
        exit="exit"
        transition={{ duration: 0.42, ease: [0.16, 1, 0.3, 1] }}
        style={{ minHeight: 0 }}
      >
        {children}
      </motion.div>
    </AnimatePresence>
  );
}
