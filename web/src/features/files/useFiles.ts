import { message } from "@tauri-apps/plugin-dialog";
import { useCallback, useEffect, useState } from "react";
import { filesApi, type KnownFiles, type LostBook } from "../../api/files";
import type { Workbook } from "../workbook/useWorkbook";

const NOTHING: KnownFiles = { recent: [], lost: [] };
const DISCARDING = { ok: "Descartar", cancel: "Conservar" };

/** Lo que se hace con archivos, además de abrir y guardar. mayLeave: si se puede dejar el libro. */
export function useFiles(workbook: Workbook, mayLeave: () => Promise<boolean>) {
  const [files, setFiles] = useState(NOTHING);
  const { ready, book, ask, command, load } = workbook;
  const path = book?.path;

  // Cada libro que se abre o cambia de nombre cambia la lista.
  useEffect(() => {
    if (!ready) {
      return;
    }
    let left = false;
    void ask(filesApi.list).then((found) => {
      if (found !== null && !left) {
        setFiles(found);
      }
    });
    return () => {
      left = true;
    };
  }, [ready, path, ask]);

  const readBackup = useCallback(() => ask(filesApi.backup), [ask]);

  return {
    ...files,
    readBackup,
    create: async () => {
      if (await mayLeave()) {
        await load(filesApi.create);
      }
    },
    recover: async (lost: LostBook) => {
      if (!(await mayLeave())) {
        return;
      }
      await load((api) => filesApi.recover(api, lost.key));
      // El recuperado puede ser el mismo libro que estaba abierto: la lista se pide igual.
      setFiles((await ask(filesApi.list)) ?? files);
    },
    discard: async (lost: LostBook) => {
      const question = `¿Descartar los cambios sin guardar de «${lost.name}»? No se podrán recuperar.`;
      const answer = await message(question, {
        title: "Suite Ofimática",
        kind: "warning",
        buttons: DISCARDING,
      });
      if (answer === DISCARDING.ok) {
        setFiles((await command((api) => filesApi.discard(api, lost.key))) ?? files);
      }
    },
    /** Al cerrar sin guardar, a sabiendas. */
    forgetChanges: () => ask(filesApi.discardChanges),
  };
}

export type Files = ReturnType<typeof useFiles>;
