import { AnimatePresence, motion } from "framer-motion";
import "./fab.css";

export default function Fab({ show = true, onClick, label, icon, position = "inline" }) {
  return (
    <AnimatePresence>
      {show && (
        <motion.button
          className={`fab fab-${position}`}
          onClick={onClick}
          aria-label={label}
          title={label}
          initial={{ opacity: 0, scale: 0.6, y: 12 }}
          animate={{ opacity: 1, scale: 1, y: 0 }}
          exit={{ opacity: 0, scale: 0.6, y: 12 }}
          transition={{ type: "spring", stiffness: 400, damping: 26 }}
        >
          {icon}
        </motion.button>
      )}
    </AnimatePresence>
  );
}
