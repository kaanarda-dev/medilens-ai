/**
 * Controllable expo-file-system mock (wired in jest.setup.ts): records uploads and deleted
 * temporary files, and lets tests resolve, fail or observe cancellation of an upload.
 * It proves app logic only — not native upload behaviour.
 */

type UploadCall = {
  uri: string;
  url: string;
  options: { headers?: Record<string, string>; uploadType?: number; httpMethod?: string };
  cancelled: boolean;
  released: boolean;
  respond: (status: number, body: unknown) => void;
  fail: (error?: Error) => void;
};

export const fsMock = {
  existing: new Set<string>(),
  deleted: [] as string[],
  uploads: [] as UploadCall[],
  /** When set, every upload resolves immediately with this response. */
  autoRespond: null as { status: number; body: unknown } | null,

  reset() {
    this.existing = new Set();
    this.deleted = [];
    this.uploads = [];
    this.autoRespond = null;
  },
};

export enum UploadType {
  BINARY_CONTENT = 0,
  MULTIPART = 1,
}

export class File {
  uri: string;

  constructor(uri: string) {
    this.uri = uri;
  }

  get exists(): boolean {
    return fsMock.existing.has(this.uri);
  }

  delete(): void {
    fsMock.existing.delete(this.uri);
    fsMock.deleted.push(this.uri);
  }

  createUploadTask(url: string, options: UploadCall['options'] = {}) {
    let resolve: (value: { status: number; body: string; headers: Record<string, string> }) => void = () => undefined;
    let reject: (error: Error) => void = () => undefined;
    const promise = new Promise<{ status: number; body: string; headers: Record<string, string> }>((res, rej) => {
      resolve = res;
      reject = rej;
    });
    const call: UploadCall = {
      uri: this.uri,
      url,
      options,
      cancelled: false,
      released: false,
      respond: (status, body) => resolve({ status, body: JSON.stringify(body), headers: {} }),
      fail: (error = new Error('Network request failed')) => reject(error),
    };
    fsMock.uploads.push(call);
    return {
      uploadAsync: () => {
        if (fsMock.autoRespond) call.respond(fsMock.autoRespond.status, fsMock.autoRespond.body);
        return promise;
      },
      cancel: () => {
        call.cancelled = true;
        reject(new Error('Upload cancelled'));
      },
      release: () => {
        call.released = true;
      },
    };
  }
}

export const Paths = {
  cache: { uri: 'file:///cache/' },
};
