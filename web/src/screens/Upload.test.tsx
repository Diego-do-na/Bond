import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { BondApiError, createMockClient, type BondClient } from "../api";
import {
  formatFileSize,
  MAX_FILE_SIZE_BYTES,
  validateFiles,
} from "../components/Dropzone";
import { createRunStore } from "../store/run";
import { Upload } from "./Upload";

function makeFile(name: string, content = "fecha,descripcion,cargo\n", type = "text/csv"): File {
  return new File([content], name, { type });
}

function makeLargeFile(name: string, sizeBytes: number): File {
  const file = new File(["x"], name, { type: "text/csv" });
  Object.defineProperty(file, "size", { value: sizeBytes });
  return file;
}

function createSpiedClient(): {
  client: BondClient;
  createRunSpy: ReturnType<typeof vi.fn>;
} {
  const base = createMockClient({ eventIntervalMs: 5000 });
  const createRunSpy = vi.fn(base.createRun.bind(base));
  const client: BondClient = {
    ...base,
    createRun: createRunSpy,
    // Avoid background timers during unit tests unless explicitly needed.
    subscribeEvents: vi.fn(() => () => {}),
  };
  return { client, createRunSpy };
}

describe("Upload screen", () => {
  it("renders privacy notice, dropzone, optional fields, and action buttons", () => {
    const { client } = createSpiedClient();
    const store = createRunStore(client);

    render(<Upload useStore={store} />);

    expect(
      screen.getByText(
        "Tus datos se tachan en tu compu antes de salir a internet"
      )
    ).toBeInTheDocument();
    expect(
      screen.getByText("Arrastra tus estados de cuenta aquí")
    ).toBeInTheDocument();

    expect(screen.getByLabelText(/Nombre completo/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Correo electrónico/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Últimos 4 dígitos/i)).toBeInTheDocument();

    const analyzeBtn = screen.getByRole("button", { name: "Analizar" });
    expect(analyzeBtn).toBeDisabled();
    expect(
      screen.getByRole("button", { name: "Probar con datos de ejemplo" })
    ).toBeEnabled();
  });

  it("shows a Spanish error when an invalid file extension is selected", () => {
    const { client, createRunSpy } = createSpiedClient();
    const store = createRunStore(client);

    render(<Upload useStore={store} />);

    const input = screen.getByLabelText(/Seleccionar archivos/i);
    const badFile = makeFile("notas.txt", "hola mundo", "text/plain");

    fireEvent.change(input, { target: { files: [badFile] } });

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/notas\.txt/);
    expect(alert).toHaveTextContent(/\.csv o \.pdf/i);
    expect(screen.getByRole("button", { name: "Analizar" })).toBeDisabled();
    expect(createRunSpy).not.toHaveBeenCalled();
  });

  it("shows a Spanish error when a file exceeds 10 MB or is empty", () => {
    const { client } = createSpiedClient();
    const store = createRunStore(client);

    render(<Upload useStore={store} />);

    const input = screen.getByLabelText(/Seleccionar archivos/i);
    const hugeCsv = makeLargeFile("gigante.csv", MAX_FILE_SIZE_BYTES + 1024);
    const emptyPdf = makeFile("vacio.pdf", "", "application/pdf");

    fireEvent.change(input, { target: { files: [hugeCsv, emptyPdf] } });

    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent(/gigante\.csv/);
    expect(alert).toHaveTextContent(/límite de 10 MB/i);
    expect(alert).toHaveTextContent(/vacio\.pdf/);
    expect(alert).toHaveTextContent(/está vacío/i);
  });

  it("lists valid CSV/PDF files with sizes, supports drag&drop and removal, and submits to createRun", async () => {
    const { client, createRunSpy } = createSpiedClient();
    const store = createRunStore(client);
    const onRunStarted = vi.fn();

    render(<Upload useStore={store} onRunStarted={onRunStarted} />);

    const csvFile = makeFile("enero.csv", "a".repeat(2048), "text/csv");
    const pdfFile = makeFile("febrero.pdf", "b".repeat(4096), "application/pdf");

    const dropzone = screen.getByRole("button", {
      name: /Arrastra tus estados de cuenta aquí/i,
    });
    fireEvent.drop(dropzone, {
      dataTransfer: { files: [csvFile, pdfFile] },
    });

    expect(screen.getByText("enero.csv")).toBeInTheDocument();
    expect(screen.getByText("2.0 KB")).toBeInTheDocument();
    expect(screen.getByText("febrero.pdf")).toBeInTheDocument();
    expect(screen.getByText("4.0 KB")).toBeInTheDocument();
    expect(screen.getByText("2 archivos seleccionados")).toBeInTheDocument();

    // Remove one file and verify list updates
    fireEvent.click(screen.getByRole("button", { name: "Quitar febrero.pdf" }));
    expect(screen.queryByText("febrero.pdf")).not.toBeInTheDocument();
    expect(screen.getByText("1 archivo seleccionado")).toBeInTheDocument();

    // Submit form
    fireEvent.click(screen.getByRole("button", { name: "Analizar" }));

    await waitFor(() => {
      expect(createRunSpy).toHaveBeenCalledTimes(1);
    });
    expect(createRunSpy).toHaveBeenCalledWith([csvFile]);
    expect(store.getState().step).toBe("privacy");
    expect(store.getState().runId).toBeTruthy();
    expect(onRunStarted).toHaveBeenCalledWith(store.getState().runId, "files");
  });

  it("calls client.createRun with demo=true and advances step when clicking demo button", async () => {
    const { client, createRunSpy } = createSpiedClient();
    const store = createRunStore(client);
    const onRunStarted = vi.fn();

    render(<Upload useStore={store} onRunStarted={onRunStarted} />);

    fireEvent.click(
      screen.getByRole("button", { name: "Probar con datos de ejemplo" })
    );

    await waitFor(() => {
      expect(createRunSpy).toHaveBeenCalledTimes(1);
    });
    expect(createRunSpy).toHaveBeenCalledWith({ demo: true });
    expect(store.getState().step).toBe("privacy");
    expect(store.getState().status).toBe("redacting");
    expect(onRunStarted).toHaveBeenCalledWith(store.getState().runId, "demo");
  });

  it("validates optional email and last4 fields when provided", async () => {
    const { client, createRunSpy } = createSpiedClient();
    const store = createRunStore(client);
    const onProfileChange = vi.fn();

    render(<Upload useStore={store} onProfileChange={onProfileChange} />);

    const input = screen.getByLabelText(/Seleccionar archivos/i);
    fireEvent.change(input, {
      target: { files: [makeFile("estado.csv", "fecha,monto\n2026-01-01,100")] },
    });

    fireEvent.change(screen.getByLabelText(/Nombre completo/i), {
      target: { value: "Ana López" },
    });
    fireEvent.change(screen.getByLabelText(/Correo electrónico/i), {
      target: { value: "correo-invalido" },
    });
    fireEvent.change(screen.getByLabelText(/Últimos 4 dígitos/i), {
      target: { value: "12a" },
    });

    fireEvent.click(screen.getByRole("button", { name: "Analizar" }));

    expect(
      screen.getByText(/correo electrónico válido/i)
    ).toBeInTheDocument();
    expect(
      screen.getByText(/exactamente los últimos 4 dígitos numéricos/i)
    ).toBeInTheDocument();
    expect(createRunSpy).not.toHaveBeenCalled();

    // Fix optional fields and submit
    fireEvent.change(screen.getByLabelText(/Correo electrónico/i), {
      target: { value: "ana@ejemplo.com" },
    });
    fireEvent.change(screen.getByLabelText(/Últimos 4 dígitos/i), {
      target: { value: "4821" },
    });
    expect(onProfileChange).toHaveBeenLastCalledWith({
      name: "Ana López",
      email: "ana@ejemplo.com",
      last4: "4821",
    });

    fireEvent.click(screen.getByRole("button", { name: "Analizar" }));

    await waitFor(() => {
      expect(createRunSpy).toHaveBeenCalledTimes(1);
    });
    expect(store.getState().step).toBe("privacy");
  });

  it("displays store/API errors without advancing step", async () => {
    const base = createMockClient({ eventIntervalMs: 5000 });
    const failingClient: BondClient = {
      ...base,
      createRun: vi
        .fn()
        .mockRejectedValue(
          new BondApiError("El servidor rechazó el archivo.", 400, "invalid_file")
        ),
    };
    const store = createRunStore(failingClient);

    render(<Upload useStore={store} />);

    fireEvent.click(
      screen.getByRole("button", { name: "Probar con datos de ejemplo" })
    );

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent(
        "El servidor rechazó el archivo."
      );
    });
    expect(store.getState().step).toBe("upload");
  });
});

describe("Dropzone helpers", () => {
  it("formats file sizes cleanly", () => {
    expect(formatFileSize(0)).toBe("0 B");
    expect(formatFileSize(512)).toBe("512 B");
    expect(formatFileSize(1536)).toBe("1.5 KB");
    expect(formatFileSize(2 * 1024 * 1024)).toBe("2.0 MB");
  });

  it("validates mixed file arrays", () => {
    const ok = makeFile("Mayo.CSV", "x,y\n1,2");
    const bad = makeFile("foto.png", "png", "image/png");
    const res = validateFiles([ok, bad]);
    expect(res.valid).toEqual([ok]);
    expect(res.errors).toHaveLength(1);
    expect(res.errors[0]).toContain("foto.png");
  });
});
