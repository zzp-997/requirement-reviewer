import { createContext, useContext } from 'react';
export const WorkbenchContext = createContext(null);
export const useWorkbench = () => useContext(WorkbenchContext);
